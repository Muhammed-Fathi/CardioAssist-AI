# Quickstart — Windows

Same package as `QUICKSTART_LINUX.md`, with the Windows-specific details: PowerShell
quoting, `py` launcher, path separators, and the temporary document store.

You need: **Python 3.11+** (from python.org, "Add python.exe to PATH"), `git`.
No model bundle, no producer keys, no database server, no OCR worker.

> These commands are written for **PowerShell 7 / Windows PowerShell 5.1** run from the
> repository root. Use `py -3.11` if `python` is ambiguous on your machine.

---

## 1. Get the code and a virtual environment

```powershell
git clone https://github.com/Muhammed-Fathi/CardioAssist-AI.git
cd CardioAssist-AI
git switch arena/4cda2423-cardioassist-ai

py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt `
                                       -r backend\requirements-dev.txt `
                                       -r research\experiments\requirements.txt
```

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -V
```

If script execution is restricted, run commands through the interpreter directly as
shown — this never requires changing the machine-wide execution policy.

## 2. Prepare the disposable demo environment

```powershell
.\.venv\Scripts\python.exe delivery\term1-shell\scripts\setup_demo.py
```

Creates, all locally:

- `.env.demo` — five generated operator secrets (git-ignored);
- `var\demo\cardioassist_demo.sqlite3` — fresh database (git-ignored);
- the migration graph to head `20261202_10`;
- the one-time local administrator;
- `var\demo\demo_state.json` — credentials and paths, no secrets.

The temporary document store is created in `%TEMP%\cardioassist-demo-docs` because the
document service refuses a private store inside the repository working tree.

### The demo document directory must be a *protected* directory

`setup_demo.py` now creates that directory **and proves it is private** (D4-E), using the
same storage-security primitives the backend uses (`ai/filesystem_security.py`): a real
directory (never a junction/reparse point) whose DACL is **protected against inheritance**
with no broad principal holding read or write rights. You should see:

```text
private document root ready and verified: ...\Temp\cardioassist-demo-docs
```

If the directory cannot be verified the script stops and tells you, rather than leaving a
backend that fails every document route. Remove the directory (it holds only disposable
demo documents), or fix the DACL manually as an administrator:

```powershell
icacls "$env:TEMP\cardioassist-demo-docs" /inheritance:r
icacls "$env:TEMP\cardioassist-demo-docs" /grant:r "$($env:USERNAME):(OI)(CI)F"
icacls "$env:TEMP\cardioassist-demo-docs" /remove "Everyone" "BUILTIN\Users" "Authenticated Users"
```

Only that one directory is touched. A plain `mkdir` is **not** enough: a new folder
inherits its parent's ACEs, so it keeps `BUILTIN\Users` / `Authenticated Users` read
access and `PrivateDocStore` refuses it. On Linux the equivalent `0700` mode is applied by
the script and the backend verifies it; nothing about Linux behaviour changed.

`note: no OCR worker is listening on 127.0.0.1:8077` is expected — see
`LIMITATIONS_AND_PENDING_AI.md` §1.

Start over with:

```powershell
.\.venv\Scripts\python.exe delivery\term1-shell\scripts\setup_demo.py --reset
```

## 3. Start the backend (window 1)

```powershell
.\.venv\Scripts\python.exe delivery\term1-shell\scripts\run_demo_backend.py
```

```text
Term 1 demo backend: http://127.0.0.1:8000
INFO:     Application startup complete.
INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
```

Two `SAWarning: Cannot correctly sort tables …` lines are expected (pre-existing
SQLAlchemy metadata-ordering warning; migrations, triggers and parity pass).

Windows Firewall may prompt on first bind — **cancel/deny** public access; loopback
works without a rule. `--host 0.0.0.0` is only for reaching the service from another
device on the same trusted network; never publish it.

## 4. Run the smoke test (window 2)

```powershell
.\.venv\Scripts\python.exe delivery\term1-shell\scripts\http_smoke_test.py
```

```text
  PASS     GET /openapi.json  ::  45 operations / 43 paths
  PASS     POST /v1/auth/login (admin)
  …
  PASS     POST /v1/assessments  ::  status=INFERENCE_UNAVAILABLE reason=real_ai_not_authorized
=== smoke test summary ===
  PASS     33
  BLOCKED  0
```

Port in use? Add `--port 8010` to the server and `--base-url http://127.0.0.1:8010`
to the smoke test.

### Raw `Invoke-RestMethod` equivalent

```powershell
$doc = Invoke-RestMethod http://127.0.0.1:8000/openapi.json
($doc.paths.PSObject.Properties | ForEach-Object {
    $_.Value.PSObject.Properties | Where-Object Name -in get,post,patch,put,delete
}).Count                                    # → 45

$login = Invoke-RestMethod -Method Post http://127.0.0.1:8000/v1/auth/login `
    -ContentType 'application/json' `
    -Body '{"email":"demo.admin@cardioassist.local","password":"demo admin password 001"}'

Invoke-RestMethod http://127.0.0.1:8000/v1/auth/me `
    -Headers @{ Authorization = "Bearer $($login.session_token)" }
```

Quoting rules that bite on Windows:

- Prefer a **here-string** or a file for JSON bodies; single quotes inside
  double-quoted PowerShell strings are literal, which is usually what you want.
- `curl` in PowerShell 5.1 is an alias for `Invoke-WebRequest` with different flags.
  Call `curl.exe` explicitly if you want real curl, and quote the JSON with `\"`.
- Paths: this package uses `pathlib` and `as_posix()` for database URLs, so
  `sqlite:///C:/…/var/demo/cardioassist_demo.sqlite3` is correct on Windows. Do not
  hand-write `sqlite:///C:\…`.

## 5. Point a client at it

- **Flutter on an Android emulator** cannot reach the host's `127.0.0.1`. Run the
  backend with `--host 0.0.0.0` and use `http://10.0.2.2:8000` from the emulator
  (details in `FLUTTER_INTEGRATION.md` §2).
- **Flutter on a physical device**: `--host 0.0.0.0` and the host's LAN IP; same
  network only.
- **React dev server** on the same machine: `http://127.0.0.1:8000` works directly;
  CORS notes are in `REACT_INTEGRATION.md` §2.
- Postman: import `POSTMAN_COLLECTION.json`, set `baseUrl` (and keep the default demo
  credentials), then run the folders top to bottom.

## 6. Line endings and Git (optional but recommended)

If Git warns `LF will be replaced by CRLF` while you edit files, set:

```powershell
git config core.autocrlf true
```

This does not affect the backend, which reads Python and JSON files normally. Do not
re-normalise the repository's committed line endings in a commit — that would create a
noisy diff for everyone else.

## Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| `python` opens the Microsoft Store | App Execution Alias stub | use `py -3.11` or install Python properly |
| `running scripts is disabled on this system` | execution policy | don't activate; call `.\.venv\Scripts\python.exe` directly |
| `503 identity_key_configuration_error` on every `/v1` route | backend started without `.env.demo` | start with `run_demo_backend.py` |
| `administrator bootstrap refused` | admin already exists in that DB | keep it, or `--reset` |
| `error: address already in use` | port taken | `--port 8010` |
| Smoke test: `BLOCKED GET /v1/me/documents :: HTTP 503` | no OCR worker **or** an unverified private-document root | start an OCR worker; otherwise follow §1 "protected directory" above — `setup_demo.py` now verifies the root and stops if it cannot be protected |
| `GET /v1/me/documents` returns **500** | pre-D4-E build with an inherited, unprotected DACL on the demo document root | update the branch; `setup_demo.py` now creates and verifies the root, and an unverifiable root is refused with `503 worker_unavailable` instead of a 500 |
| `Private document root must be outside the repository working tree` | a hand-set `CARDIOASSIST_PRIVATE_DOC_DIR` points inside the repo | delete it from `.env.demo` and `--reset` |
| Firewall prompt | first bind | allow **private** networks only, never public |

## Cleanup

```powershell
# Ctrl+C the backend first
Remove-Item -Recurse -Force var\demo, .env.demo -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force "$env:TEMP\cardioassist-demo-docs" -ErrorAction SilentlyContinue
```
