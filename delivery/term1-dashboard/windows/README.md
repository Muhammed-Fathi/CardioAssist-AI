# Owner-local Windows deployment package (URC)

**STATUS: NOT_EXECUTED_IN_ARENA. Every Windows-native step in this package is an
OWNER_LOCAL acceptance item.** What Arena verified is listed in §7 and is limited to
source parity, refusal paths and pure decision logic. Nothing here is a claim that
the deployment works on your machine.

This package replaces the fragmented command list in the unified runbook with four
scripts and a single ordered procedure. It grants nothing, starts nothing by
default, and never carries an authorization phrase: the four decisions are typed by
you, one at a time.

---

## 1. What each file is

| File | Role | Privilege |
| --- | --- | --- |
| `phase-a-prepare.ps1` | identity, custody, runtimes, database preflight, fresh ops layout, worker launcher and token | standard |
| `phase-b-authorize.ps1` | runs exactly ONE of the four decisions, then reads the durable state back | standard |
| `phase-c-launch.ps1` | starts one role under its own account, or inspects, or stops | standard |
| `describe_acl.py` | reads a security descriptor and prints SIDs as JSON (no policy) | — |
| `classify_acl.py` | applies the isolation policy to that output | — |
| `probe_worker_access.py` | kernel `AccessCheck` against a real worker logon token | — |
| `ntfs_effective_access.py` | the pure decision logic, unit-tested off-Windows | — |

The Python files are called by the scripts; you do not run them by hand except
`probe_worker_access.py`, which the phase-A script invokes for you.

---

## 2. FIRST COMMAND

Run in a **standard, non-elevated** PowerShell 5.1 or PowerShell 7 window, in the
checkout at the approved revision. Nothing below needs Administrator, and this
package never performs a drive-wide ACL change.

```powershell
cd E:\CardioAssist-URC-R2-c9ddb3c
.\delivery\term1-dashboard\windows\phase-a-prepare.ps1 `
    -RepoRoot            "E:\CardioAssist-URC-R2-c9ddb3c" `
    -WorkRoot            "E:\CAI-URC-Final-01" `
    -PreparedDatabase    "E:\CAI-URC-Final-01\urc.sqlite3" `
    -ApprovedCommit      "<the approved commit SHA>" `
    -ApprovedTree        "<the approved tree SHA>" `
    -BackendPython       "E:\CardioAssist-Term1-Shell\.venv\Scripts\python.exe" `
    -OcrPython           "E:\CardioAssist-Term1-Prototype\.venv\Scripts\python.exe" `
    -WorkerPython        "E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe" `
    -BundleRoot          "E:\CardioAssist_AI_GitHub_Starter\data\experiments\cai_real_cleveland_d047_20261027T070610Z_deffa577" `
    -Tesseract           "C:\Program Files\Tesseract-OCR\tesseract.exe" `
    -BackendAccount      ".\cai-backend" `
    -OcrAccount          ".\cai-ocr" `
    -WorkerAccount       ".\cai-a1-stage-worker" `
    -PreparedStageApplied
```

**Expected output.** A line per fact, then `PHASE_A=OK` and exit 0. The facts you
must read rather than skim:

```
WORKTREE                           CLEAN
DATABASE_SHA256_PRE                355893F6...   (must match your preflight)
DATABASE_INTEGRITY                 ok
ACTIVATION_STATE                   DISABLED
STAGE_ROWS_A3_PUBLICATION_GRANT    0
STAGE_ROWS_A3_EXECUTION_EVIDENCE   0
STAGE_ROWS_A3_OCR_SCOPE_GRANT      0
STAGE_ROWS_A3_PATIENT_B_GRANT      0
WORKER_PINS                        {"numpy": "1.26.4", "scipy": "1.15.3", ...}
TESSERACT_LANGS                    eng,osd
ACCOUNT_WORKER                     .\cai-a1-stage-worker (S-1-5-...)
IDENTITIES_NOT_DISTINCT            (must be absent)
OWNER_TO_WORKER_AUTHORITY_HANDOFF  READ_ONLY_VERIFICATION_PROVEN
OPS_ROOT_ACL                       PRIVATE (verify_access_control)
DATABASE_UNCHANGED                 true
PHASE_A=OK
```

**STOP CONDITIONS.** Phase A refuses, prints `PHASE_A=FAIL` with the blocker codes,
and exits **2** when any of these is true. Do not work around any of them:

| Blocker | What it means |
| --- | --- |
| `commit_mismatch` / `tree_mismatch` | the checkout is not the approved revision |
| `working_tree_dirty` | the activation gate and signed admission would refuse this checkout |
| `database_integrity` / `database_foreign_key` | the prepared database is not sound |
| `prepared_stage_not_empty` | an `a3_*` table has rows; this is not a pristine prepared stage |
| `activation_not_disabled` | activation is already on; stop and report before anything else |
| `runtime_dependencies` | a role's interpreter lacks a module that role needs |
| `identities_not_distinct` / `role_is_administrator` / `role_is_the_owner` | the isolation is not in place |
| `ops_root_exists` | a previous ops root is present; it may hold stale admission evidence |
| `authority_handoff_unproven` | the kernel probe did not establish read-only access |

A **skipped** kernel probe (exit 3) is recorded as `UNPROVEN`, not as a pass. It is
your decision whether to continue with it unproven, and it must be reported that way.

---

## 3. Phase B — four decisions, four commands

Run each of these as its own command, in order. Each prompts for its own phrase; the
phrase is in the unified runbook and is not repeated in this package on purpose.

```powershell
cd E:\CardioAssist-URC-R2-c9ddb3c
$B = @{
    OpsRoot       = "E:\CAI-URC-Final-01-Ops"
    RepoRoot      = "E:\CardioAssist-URC-R2-c9ddb3c"
    DeploymentId  = "<the canonical UUID you are using>"
    DatabaseUrl   = "sqlite:///E:/CAI-URC-Final-01/urc.sqlite3"
    BackendPython = "E:\CardioAssist-Term1-Shell\.venv\Scripts\python.exe"
}

.\delivery\term1-dashboard\windows\phase-b-authorize.ps1 @B -Decision activation
.\delivery\term1-dashboard\windows\phase-b-authorize.ps1 @B -Decision admission
.\delivery\term1-dashboard\windows\phase-b-authorize.ps1 @B -Decision ocr-scope
.\delivery\term1-dashboard\windows\phase-b-authorize.ps1 @B -Decision patient-b `
    -AssessmentId "<the completed assessment UUID>"
```

Rules this script enforces for you:

* it re-checks the revision against the Phase A report before every write, and
  refuses if the checkout drifted;
* pressing Enter at any prompt **aborts that decision** and changes nothing;
* every write is read back durably — the OCR scope from the database row, Patient B
  through the read-only capability command, activation through the read gate;
* `-Decision status` and `-Decision revoke` are available and are the only ones you
  should run outside the four-step order.

**Patient B timing.** It refuses until an assessment has completed
(`assessment_has_no_result`). That is correct: the grant names a result id, so there
is nothing to disclose before one exists.

---

## 4. Phase C — start the roles

One command per role, in this order. Nothing starts by default; `-Role` is required.

```powershell
.\delivery\term1-dashboard\windows\phase-c-launch.ps1 @B -Role backend `
    -BackendAccount ".\cai-backend"
```

Before the OCR role, write the protected config. The launcher refuses unknown keys,
and the four values below are the ones it requires.

`CARDIOASSIST_OCR_WORKER_URL` is deliberately **not** in this file: it is a
*backend* setting (the backend dials the worker), and the worker's allowlist does not
contain it, so putting it here would make the launcher refuse. It belongs in the
backend's environment.

```powershell
$OcrConfig = Join-Path $B.OpsRoot "secrets\ocr-worker-config.json"
@{
    CARDIOASSIST_OCR_IPC_TOKEN     = (Read-Host "OCR IPC token (32+ chars, generate one)")
    CARDIOASSIST_PRIVATE_DOC_DIR   = "<the private document root, outside the repo>"
    CARDIOASSIST_TESSERACT_CMD     = "C:\Program Files\Tesseract-OCR\tesseract.exe"
    TESSDATA_PREFIX                = "C:\Program Files\Tesseract-OCR\tessdata"
} | ConvertTo-Json | Set-Content $OcrConfig -Encoding utf8
icacls $OcrConfig /inheritance:r /grant:r "$([Security.Principal.WindowsIdentity]::GetCurrent().User.Value):F" "S-1-5-18:F" "S-1-5-32-544:F"
```

The backend needs the C2 settings too — it owns the private document root and it is
the side that dials the worker. These three come from a second protected file:

```powershell
$BackendConfig = Join-Path $B.OpsRoot "secrets\backend-config.json"
@{ CARDIOASSIST_PRIVATE_DOC_DIR = "<the same private document root>" } |
    ConvertTo-Json | Set-Content $BackendConfig -Encoding utf8
icacls $BackendConfig /inheritance:r /grant:r "$([Security.Principal.WindowsIdentity]::GetCurrent().User.Value):F" "S-1-5-18:F" "S-1-5-32-544:F"
```

and the IPC token must exist in both places with the **same** value — the worker gets
it from its config file, the backend from this one:

```powershell
# one value, two files: the worker's config and the backend's token file
$Token = (Get-Content $OcrConfig -Raw | ConvertFrom-Json).CARDIOASSIST_OCR_IPC_TOKEN
Set-Content (Join-Path $B.OpsRoot "secrets\ocr-ipc.token") -Value $Token -NoNewline -Encoding ascii
icacls (Join-Path $B.OpsRoot "secrets\ocr-ipc.token") /inheritance:r /grant:r "$([Security.Principal.WindowsIdentity]::GetCurrent().User.Value):F" "S-1-5-18:F" "S-1-5-32-544:F"
Remove-Variable Token
```

Then:

```powershell
.\delivery\term1-dashboard\windows\phase-c-launch.ps1 @B -Role ocr -OcrAccount ".\cai-ocr" -OcrPython "<ocr python>"
.\delivery\term1-dashboard\windows\phase-c-launch.ps1 @B -Role worker -WorkerAccount ".\cai-a1-stage-worker" -WorkerPython "<worker python>"
.\delivery\term1-dashboard\windows\phase-c-launch.ps1 @B -Role dashboard -DashboardPython "<dashboard venv python>"
```

**Expected.** `BACKEND=READY` includes `BACKEND_OPERATIONS=47` read from the live
OpenAPI — a listener alone is not treated as a working API.

**The identity check is the point.** Every role prints `PROCESS_OWNER=`. If it is
your own account the script refuses with `*_is_running_as_the_owner`, because a
different interpreter is not a different Windows security identity. For the worker
it also prints each **child** pid and its owner, because the supervisor's identity
and the worker's are two different claims.

`WORKER_STAGE=listener_ready` is deliberately narrow. `LISTENED` is not proof that
an assessment executed; admitted, completed and durably-committed are recorded
separately in Phase D.

Cleanup:

```powershell
.\delivery\term1-dashboard\windows\phase-c-launch.ps1 @B -Role stop
```

`WORKER_CLEANUP=COMPLETE` is printed only after the ports are free **and** no
`run_worker.py` process remains. If either is false the script exits 2.

---

## 4b. Phase D — bounded acceptance, with evidence classes

Run after the assessments you want to record. Each prompt asks what you actually saw
and **defaults to `NOT_RUN`**: pressing Enter never records a pass.

```powershell
.\delivery\term1-dashboard\windows\phase-d-accept.ps1 @B `
    -DatabaseUrl $B.DatabaseUrl -BackendPython $B.BackendPython -Items all
```

Every item is written with the class it really has:

| Class | Means |
| --- | --- |
| `GENUINE` | the original Cleveland D-047 artifact actually executed (read from a `GENUINE` evidence row, not asserted by a prompt) |
| `NATIVE` | a native Windows resource was used — a raster page through Tesseract, a real account token |
| `FIXTURE` | an authorization-behaviour assertion on fabricated content |
| `VISUAL` | a human looked at a rendered screen |
| `NOT_RUN` | not attempted, with the reason |

`CLINICAL_USE=NOT_AUTHORIZED` is written into the evidence file unconditionally. A
`FIXTURE` row is never scientific evidence, and this script will not label it as such.

If `-Items cleanup` fails, phase D exits **2** and writes **no** evidence file: a
report over a machine that still has an orphaned worker holding the port is not
acceptable evidence.

---

## 5. The custody blocker you must read before Phase C

The owner's preflight found no direct `Allow` ACE for the three restricted accounts
on the original bundle or the signing key. That is **not** the same as "the worker
can authenticate the artifact". Two separate facts:

1. **The bundle.** If the worker token cannot read the bundle, the worker cannot
   verify the manifest HMAC over it, and completion never happens. Phase A's kernel
   probe answers this with `AccessCheck`, not by reading `icacls`.
2. **The signing key.** The worker process loads the key, because
   `verify_trusted_local_bundle` needs it to recompute the manifest HMAC. Holding
   that key is therefore **signing capability**, not read-only verification
   capability. The existing strict-private custody check admits only the owner,
   `SYSTEM` and `Administrators` on the key — so granting the worker SID read on the
   key would both widen the trust boundary and hand over signing authority.

**Therefore this package does not grant the worker access to the key, and it does not
propose doing so.** `OWNER_TO_WORKER_AUTHORITY_HANDOFF` reports what the probe could
actually establish. If the worker cannot read the bundle, or if satisfying it would
require key access, **stop and report** — that is a reviewed correction proposal for
Central, not an ACL you apply yourself. See
`docs/term1/final_assembly/URC_OWNER_WINDOWS_RUNBOOK.md` §10b and
`docs/term1/final_assembly/URC_R3_OWNER_NATIVE_HANDOFF.md`.

---

## 6. What this package deliberately does not do

* It does not issue an authorization. No phrase appears in any script, and a test
  enforces that.
* It does not read, copy, print or relocate the signing key.
* It does not migrate, stamp, recreate or delete the prepared database. Phase A
  opens it with `mode=ro&immutable=1` and re-hashes it to prove it did not change.
* It does not touch `E:\CAI-A2-D4R4-Pass-01` or `E:\CAI-A2-D4R4-Integration`.
* It does not perform drive-wide ACL changes, `takeown`, or `/reset`.
* It does not claim native Windows acceptance from a POSIX test run.

---

## 7. What Arena actually verified

Executed here, on Linux, and no more:

* every PowerShell script parses under a real PowerShell grammar
  (`tree_sitter_powershell`), including the here-strings;
* `ntfs_effective_access` decision logic: deny-before-allow precedence, universal
  token SIDs, inherit-only refusal, and the protected-resource classifier;
* `probe_worker_access.py` and `describe_acl.py` both refuse with `windows_only`
  off Windows rather than silently succeeding;
* entry-point parity: each `-m` module the package invokes exists and has a
  `__main__` guard, and the package never starts the OCR module that does not exist
  or the educational worker as a bare module;
* environment parity: the worker URL/token and OCR variable names are the ones the
  implementation reads, and the prepared stage is selected by constructor argument
  because **nothing reads an environment variable for it**;
* the scripts embed no confirmation phrase, no `--confirm`, and no key material
  handling;
* the scripts contain no `alembic upgrade`, no `takeown`, no `/reset`, and no
  historical-deployment path outside an explicit prohibition.

Not executed here, and therefore unproven: every native Windows check, the kernel
`AccessCheck` probe, real account isolation, the DACLs, the dashboard rendering, the
genuine model execution and the native Tesseract OCR. Those are the owner's.

---

## 8. Known gaps this package does not close

* **The worker's key access is unresolved, by design** (§5). This is the one item
  that can stop Phase C legitimately.
* **`run_backend.py` opens the prepared stage for any local process that can read
  the ops root.** The selection is a constructor argument, not an authorization, and
  it is treated that way: the durable activation, publication, OCR and Patient B
  gates remain the authorities.
* **The dashboard has no automated visual acceptance.** It is a browser item.
* **Phase C does not verify that an assessment executed.** That is Phase D, by
  design, because `LISTENED` is not execution.
