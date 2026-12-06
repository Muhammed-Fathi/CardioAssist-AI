# URC-R3 — owner-native deployment automation and isolation handoff

**Date:** 2026-12-01 · **Branch:** `arena/4cda2423-cardioassist-ai`
**Entry identity:** `c9ddb3c90e802cc8d43d4b4ec79ef69c41ebcfeb` / tree `147ecd1bce12479a0966070791f38f199906865a`

This is an **operational handoff**, not a feature phase. No scientific, explanation,
backend, dashboard, authorization, migration or research contract was reopened.

---

## 1. Status

```
CHECKPOINT                                 = URC_OWNER_NATIVE_DEPLOYMENT_AUTOMATION
ENTRY_IDENTITY                             = PASS
PREVIOUS_ACCEPTED_COMPONENTS               = PRESERVED
STRICT_PRIVATE_WINDOWS_CUSTODY             = UNCHANGED (accepts owner/SYSTEM/Administrators only)
OWNER_TO_WORKER_AUTHORITY_HANDOFF          = BLOCKER_IDENTIFIED (see §4)
SIGNING_AUTHORITY_TRANSFER                 = NONE_PROPOSED (explicit approval required)
PROTECTED_SOURCE_AND_RUNTIME_PLAN          = DEFINED, owner-local discovery required
DATABASE_PRESERVATION                      = PASS (read-only, immutable, hash-compared)
EFFECTIVE_ACCOUNT_ACCESS_PROBES            = IMPLEMENTED, NOT_EXECUTED (Windows only)
OCR_PRIVATE_RESOURCE_ISOLATION             = DEFINED, NOT_EXECUTED
OCR_ENTRY_POINT_PARITY                     = PASS (defect corrected)
BACKEND_ENTRY_POINT_PARITY                 = PASS (defect corrected)
WORKER_LAUNCHER_PARITY                     = PASS
DASHBOARD_DEPENDENCY_PLAN                  = PASS (separate venv, reviewed manifest)
POWERSHELL_AUTOMATION                      = PASS (parses; behaviour unproven on Windows)
EXPLICIT_OWNER_AUTHORIZATION_FLOW          = PASS (no phrase in any script)
WINDOWS_NATIVE_ACCEPTANCE                  = OWNER_LOCAL_PENDING
ORIGINAL_MODEL_MODIFIED                    = NO
KEY_REGENERATED                            = NO
OLD_DEPLOYMENTS_MODIFIED                   = NO
EDUCATIONAL_ACTIVATION                     = NOT_AUTHORIZED
OCR_OPERATIONAL_AUTHORIZATION              = NOT_GRANTED
PATIENT_DISPLAY_B                          = NOT_AUTHORIZED
CLINICAL_USE                               = NOT_AUTHORIZED
MERGE                                      = HOLD
```

---

## 2. Two real defects found and corrected

Both were in the *documented* procedure, and both would have cost the owner a
troubleshooting session. Neither is a Windows question, so neither needed Windows.

### 2.1 The OCR worker entry point did not exist

The unified runbook started the OCR worker as:

```powershell
& "$OcrVenv\Scripts\python.exe" -m term1_ai_worker.ocr_worker
```

`term1_ai_worker/ocr_worker.py` **does not exist**. The daemon is
`backend.app.term1_c2_documents.worker`. Worse, that daemon cannot be started from a
logon session at all: `verify_sanitized_env` refuses any variable outside a strict
14-name allowlist, and an interactive session carries dozens. The reviewed launcher
`backend/app/term1_c2_documents/windows_launch_worker.py` exists precisely to build
that allowlist from a protected config file, and the runbook never mentioned it.

Both the runbook and the package now use the launcher. Runbook §10 carries the
correction and the reason.

### 2.2 The prepared-stage opt-in was a variable nothing reads

The runbook told the owner:

```powershell
$env:CARDIOASSIST_ALLOW_PREPARED_STAGE = "1"
```

No code reads that name. `allow_prepared_integration_stage` is a **constructor
argument** to `create_app`. The effect of following the old procedure was that the
backend would refuse to start against the owner's prepared database with
*"Database is at the prepared A3 actual-integration stage…"* — with the owner
believing they had opted in. Runbook §9 now generates a launcher that passes the
argument, and a test asserts that no code reads the variable.

### 2.3 Found by this package's own tests

The documented OCR **worker** config initially contained
`CARDIOASSIST_OCR_WORKER_URL`. That is a *backend* setting (the backend dials the
worker); it is not in the worker's allowlist, so the launcher would have refused to
start. The test that checks the config keys against `ALLOWED_ENV` caught it before the
owner did.

---

## 3. The package

`delivery/term1-dashboard/windows/`

| File | Role |
| --- | --- |
| `README.md` | the single ordered procedure, first command, expected output, stop conditions |
| `phase-a-prepare.ps1` | revision, database, runtimes, identities, custody, ops layout, worker launcher |
| `phase-b-authorize.ps1` | exactly ONE decision per invocation, phrase typed by the owner, durable read-back |
| `phase-c-launch.ps1` | one role per invocation, each verified by its **process owner**; `stop`; `inspect` |
| `phase-d-accept.ps1` | acceptance recorded by **evidence class**, never a bare PASS |
| `describe_acl.py` | reads a security descriptor and prints SIDs (no policy) |
| `classify_acl.py` | applies the isolation policy |
| `probe_worker_access.py` | kernel `AccessCheck` against a real worker logon token |
| `ntfs_effective_access.py` | the pure decision logic, tested off-Windows |

Design decisions worth naming:

* **Phase A starts nothing.** A test asserts it contains no `Start-Process`,
  `Start-Service` or `Start-Job`, so preparation cannot be mistaken for deployment.
* **Phase B carries no phrase.** Every phrase lives in the CLI and is typed at a
  prompt. Pressing Enter aborts that decision and changes nothing. A test asserts no
  script embeds any of the six phrases.
* **Phase C verifies the process owner**, from `Win32_Process.GetOwner` on the child
  pid, and refuses if it is the owner's own account. For the worker it also checks
  each **child** worker pid, because the supervisor's identity and the worker's are
  two different claims.
* **Phase D defaults to `NOT_RUN`.** Enter never records a pass; `GENUINE` is read
  from a durable evidence row, not asserted by a prompt; a failed cleanup exits 2 and
  writes no report.

---

## 4. The custody blocker — reported, not worked around

This is the item Central asked to be reported precisely rather than solved by
widening an ACL, and it is a genuine obstruction.

### 3.1 What the worker actually needs

`admit_educational_artifact` calls `verify_trusted_local_bundle(..., signing_key=...)`,
and that function recomputes the manifest HMAC over the artifact bytes
(`hmac.new(signing_key, canonical, sha256)`, `ai/packaging.py:1366-1371`). So the
worker process must hold the **key bytes**, not merely read the artifact. Holding that
key is signing capability for any manifest it chooses, not read-only verification.

### 3.2 What the custody policy requires

`_load_and_verify_local_signing_key` → `verify_access_control(strict_private=True)`, and
`evaluate_windows_dacl_policy` with `strict_private=True` rejects **any** Allow ACE whose
SID is outside `{current_user_sid, SYSTEM, Administrators}` — regardless of mask
(`ai/filesystem_security.py:389, 421-431`). A read-only ACE for the worker SID fails
that check just as a full-control ACE would.

The same evaluation requires the caller's own SID to hold a read bit. So:

* if the worker is the caller and holds no ACE, the key check fails on
  `Current Windows user lacks verified effective read access`;
* if the worker is the caller and holds a read ACE, the key check fails on
  `Unauthorized principal … holds NTFS access mask` — **by design, not by oversight**.

### 3.3 The conclusion

There is no DACL arrangement that lets a distinct restricted worker account load this
key while the accepted strict-private policy still passes. That is the policy working
as intended: it says a private signing key belongs to one custodian identity.

Admitting the worker's SID would require **both** widening the trust boundary **and**
handing a restricted least-privileged account signing authority. Central's instruction
is explicit that this needs separate approval, and that it must not be done silently.
**It has not been done.** `probe_worker_access.py` therefore establishes and reports
only whether the worker can **read the artifact** read-only — with write denied — and
`OWNER_TO_WORKER_AUTHORITY_HANDOFF` is reported honestly as `BLOCKER_IDENTIFIED`
rather than as a pass.

### 3.4 If this blocks Phase C

It may. The honest sequence is: run Phase A, read
`OWNER_TO_WORKER_AUTHORITY_HANDOFF`, and if the artifact is not read-only-readable by
the worker token, **stop and report**. The two candidate resolutions are both review
items, not operator actions, and neither is implemented here:

1. a reviewed custody design in which the key is loaded by the custodian and only
   *derived verification material* crosses to the worker — which changes the accepted
   custody model and needs its own review; or
2. an explicit, approved decision to allow a named worker SID read on the key,
   accepting the signing-authority consequence in writing.

Neither is proposed as done. Recorded as an owner-local acceptance blocker.

---

## 5. Effective access, not direct ACE presence

The owner's preflight reported broad-group Allow ACEs on the repository, work root,
database and two runtimes, and no direct ACE for the three restricted accounts on the
bundle or key. Central is right that neither is an effective-access determination.

The package answers the question with two separate tools, and keeps them separate:

* `ntfs_effective_access.evaluate_access` expands the token's groups **and** the
  universal SIDs (`Everyone`, `Authenticated Users`, `NETWORK`, `INTERACTIVE`,
  `BUILTIN\Users`), applies deny ACEs before allow ACEs, and refuses to guess at
  inherit-only or unknown ACE types. `BUILTIN\Users` is included because a local
  account is a member of it by default — which is exactly why the owner's broad-group
  finding matters.
* `probe_worker_access.py` obtains a real logon token with `LogonUserW` and runs Win32
  `AccessCheck` through the **accepted** functions
  (`check_effective_access_with_token`, whose `ok=True` means *read-only mask granted,
  every mutation right proven denied*). The kernel verdict is the authority; where the
  two disagree the kernel wins and Phase A stops.

`classify_protected_resource` also reports any non-broad, non-trusted ACE on a private
resource rather than ignoring it, because an unnamed account's grant is still a grant.

---

## 6. Five stages, still five

`LISTENED` remains only a listener announcement. Phase C prints
`WORKER_STAGE=listener_ready` and says so in the same line. Phase D is where execution
is recorded, and it reads the durable evidence row rather than trusting the supervisor's
banner. The runbook's five-stage table is unchanged and now pinned by a test that also
covers the corrected OCR entry point.

---

## 7. What Arena verified, and what it did not

**Executed here (Linux, disposable material):**

| Suite / check | Result |
| --- | --- |
| `test_urc_owner_native_deployment_scripts.py` (new) | **37 passed** |
| `test_urc_operational_commands.py` | **29 passed** (27 + 2 for the corrected entry point and variable) |
| Six URC suites together | **93 passed** |
| `tests/backend/c3` | **451 passed, 10 skipped** |
| Continuous workflow + real-worker port handover | **3 passed** |
| `scripts/verify_term1_integrated.py` | **10/10 areas passed** |
| PowerShell grammar parse of all four scripts | **parses clean** |
| `ruff check` on the new files | **clean** |

The entry-point parity tests are the substantive ones: each `-m` module the package
invokes is asserted to exist and to have a `__main__` guard, the ASGI target is
asserted to define `app`, the environment names are read from the implementation, and
the prepared stage is asserted to be a constructor argument because
`CARDIOASSIST_ALLOW_PREPARED_STAGE` is not read anywhere.

**Not executed here, and therefore unproven:** every native Windows check, the kernel
`AccessCheck` probe against a real worker token, actual account isolation and DACLs,
Streamlit rendering, genuine model execution, and native Tesseract OCR.

```
WINDOWS_NATIVE_ACCEPTANCE  = OWNER_LOCAL_PENDING
GENUINE_SCIENTIFIC_EVIDENCE = NOT_CLAIMED (fixtures are fixtures)
CLINICAL_USE               = NOT_AUTHORIZED
```

---

## 8. Preservation

* The prepared database is opened `mode=ro&immutable=1` and re-hashed; Phase A stops if
  the hash changed. No `alembic upgrade`, `stamp`, `DROP TABLE` or delete appears in
  any script — tested.
* `E:\CAI-A2-D4R4-Pass-01` and `E:\CAI-A2-D4R4-Integration` are never touched, and a
  script that would place the ops root inside either refuses.
* The artifact bytes are not modified and the key is not regenerated: no script
  contains the key filename, an override path, or copy/write/encode of key material —
  tested.
* No drive-wide ACL change: the only ACL writes are `/inheritance:r` + `/grant:r` on
  directories and files **the package just created**, and there is no `takeown` and no
  `/reset` — tested.
* Production changes: **zero** beyond the two runbook corrections Central required and
  the new delivery package. No backend, dashboard, model or contract file was edited.

---

## 9. Owner execution sequence, condensed

Full procedure and expected output: `delivery/term1-dashboard/windows/README.md` §2-§4.

1. `phase-a-prepare.ps1` — standard PowerShell, non-elevated. Stop on any blocker.
2. `phase-b-authorize.ps1 -Decision activation` — type the phrase; Enter aborts.
3. `-Decision admission` — then `-Decision ocr-scope` — then, after a completed
   assessment, `-Decision patient-b`. Four separate commands, four separate decisions.
4. `phase-c-launch.ps1 -Role backend`, then write the two protected config files, then
   `-Role ocr`, `-Role worker`, `-Role dashboard`.
5. `phase-d-accept.ps1 -Items all`, then `-Role stop` via phase C or `-Items cleanup`.
6. Read `phase-d-evidence.json` before writing any report: `FIXTURE` is not genuine
   evidence and `NOT_RUN` is not a pass.

`MERGE=HOLD`.
