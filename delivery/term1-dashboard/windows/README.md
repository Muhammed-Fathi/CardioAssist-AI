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
| `phase-a-prepare.ps1` | identity, custody, runtimes, database preflight, per-role layout, both worker launchers and the token | standard |
| `phase-b-authorize.ps1` | runs exactly ONE of the four decisions, then reads the durable state back | standard |
| `phase-c-launch.ps1` | starts one role under its own account, or inspects, or stops | standard |
| `describe_acl.py` | reads a security descriptor and prints SIDs as JSON (no policy) | — |
| `classify_acl.py` | applies the isolation policy to that output | — |
| `probe_worker_access.py` | kernel `AccessCheck` against a real worker logon token | — |
| `ntfs_effective_access.py` | the pure decision logic, unit-tested off-Windows | — |
| `probes/check_runtime.py` | proves each role's interpreter has the imports its closure needs, and not the ones it must not have | — |
| `probes/read_prepared_database.py` | read-only census of the prepared database (`mode=ro&immutable=1`) | — |
| `probes/check_ops_root_policy.py` | asserts the new ops root is private, using the accepted verifier | — |
| `probes/verify_role_layout.py` | per-account effective access for every role against every object | — |
| `probes/windows_account.py` | resolves an account to its SIDs and reads a path's DACL | — |
| `probes/read_activation_state.py` | durable activation/publication read-back through the application gate | — |
| `probes/read_ocr_scope_state.py` | durable OCR scope read-back, with `--expect-state` | — |
| `probes/read_durable_counts.py` | durable counts for Phase D, from the real schema | — |

The Python files are called by the scripts; you do not run them by hand except
`probe_worker_access.py`, which the phase-A script invokes for you.

**Every probe is passed to Python as a FILE, with `-I`.** A multi-line program handed
to `python -c` is rewritten by PowerShell 5.1 (quoting, line continuation, console
encoding), and the resulting failure is indistinguishable from a genuine refusal.
`-I` also keeps a package that happens to be installed in your profile from standing
in for a role's real dependency closure.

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
    -DashboardAccount    ".\cai-dashboard" `
    -HmacKeyDir          "$env:LOCALAPPDATA\CardioAssistAI" `
    -HmacKeyFile         "$env:LOCALAPPDATA\CardioAssistAI\local_bundle_hmac_v1.key" `
    -PreparedStageApplied
```

`-HmacKeyDir` is **mandatory** and has no default. The original key's location is named
by you, not guessed by the script; a probe that assumed the documented default would be
proving a fact about a path you never named. `-HmacKeyFile` is optional but strongly
preferred: a directory that denies read says nothing about a file whose own ACE grants
it.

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
ORIGINAL_HMAC_KEY_ACCESS           DENIED_FOR_WORKER
ACCOUNT_DASHBOARD                  .\cai-dashboard (S-1-5-...)
ROLE_LAYOUT                        PASS (role-layout.json)
RUNTIME_WORKER                     ... (closure complete)
RESTRICTED_WORKER_LAUNCHER         ...\launchers\run_worker_restricted.py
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
| `authority_handoff_probe_skipped` | the mandatory kernel probe was not run; **nothing downstream may proceed** |
| `authority_handoff_unproven` | the worker cannot read the artifact, or **can** read the key |
| `role_layout_failed` | a role can reach something it must not (see `LAYOUT_FAILURE=`) |
| `runtime_dependencies` | a role's interpreter lacks its closure, or holds one it must not |
| `hmac_key_dir_missing` | the key directory you named does not exist |
| `key_and_artifact_share_a_tree` | the bundle sits under the key directory; the two custody questions would be the same question |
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

## 5. The custody question, and how R4 answers it

The R3 preflight found no direct `Allow` ACE for the restricted accounts on the
original bundle or the signing key, and reported `OWNER_TO_WORKER_AUTHORITY_HANDOFF`
as unproven. Two separate facts were tangled there:

1. **The bundle.** If the worker token cannot read the bundle, it cannot verify the
   artifact, and completion never happens. Phase A answers this with a kernel
   `AccessCheck`, not by reading `icacls`.
2. **The signing key.** The owner path's `verify_trusted_local_bundle` recomputes the
   manifest HMAC, so it needs the key. Holding that key is **signing capability**, not
   read-only verification. The `strict_private` policy admits only the owner, `SYSTEM`
   and `Administrators` on the key, so a worker running as its own account can never
   pass it — and granting read would widen the trust boundary and hand over the
   authority the key represents.

**R4 does not grant the worker the key and does not weaken `strict_private`.** Instead
there are two role-specific launch paths, and the restricted one needs no key at all:

| | owner path | restricted path |
| --- | --- | --- |
| launcher | `launchers\run_worker.py` | `launchers\run_worker_restricted.py` |
| context builder | `admitted_context(..., signing_key=...)` | `restricted_admitted_context(...)` — no key parameter |
| artifact authentication | manifest HMAC recomputed in-process | Ed25519 attestation from the owner, verified against a public trust anchor |
| key in the process | yes | **no, in any form** |
| admission document | read and HMAC-verified by the worker | verified by the owner; the worker reads the attestation |

The owner runs `attest` once, in the owner's own process, with the original key: it
re-authenticates the admission, re-verifies the bundle, checks the D-047 identity,
captures the exact bytes, and signs a deployment-specific statement about them. The
worker verifies that signature and then checks the bytes against it.

Two things this does **not** claim:

* An Ed25519 signature is not proof of owner custody, not proof of filesystem
  protection, and not proof of producer compatibility. It is a statement by a key
  holder. What makes it usable is that the trust anchor is protected and separate, and
  that the caller pins the key id from its own records rather than from a file.
* The worker does not verify the manifest HMAC. It cannot. It requires the attestation
  to name the pinned producer key id, so an attestation issued after verifying under
  some other key is refused — but the HMAC check itself happens on the owner's side.

### The two probes Phase A now makes decisive

`probe_worker_access.py` runs as the worker's real logon token and asks two questions:

* can the worker **read the artifact**, with every mutation right denied? — must be YES
* can the worker **read the original HMAC key**, directory or file? — must be NO

Exit `2` and exit `3` are both blockers. A probe that was not run cannot authorize a
later phase, so Phase B refuses to run at all unless Phase A succeeded.

---

## 5b. R4 — the restricted worker, step by step

This is the procedure that replaces "give the worker the key and hope". Each step is one
command, and the next step refuses if the previous one did not genuinely succeed.

### 5b.1 Owner: create the deployment signing key (once)

**This is a deliberate owner decision, not a setup step.** Nothing generates the key
automatically, and no script will create one for you. The phrase is typed, not passed.

```powershell
cd E:\CardioAssist-URC-R2-c9ddb3c
.\$venv\Scripts\python.exe -m term1_ai_worker.d4r1_deployment_keys_cli key init `
    --key-dir "E:\CAI-URC-Final-01\deployment-key"
```

Expected: `DEPLOYMENT_KEY_CREATED=True`, `PUBLIC_KEY_ID=<16 hex>`, then the prompt.

```
Type the key authorization phrase:
```

Type exactly:

```
I authorize creation of one deployment attestation signing key on this local deployment only.
```

Record the printed `PUBLIC_KEY_ID` in the deployment record. It is the value the
worker's launcher will be pinned to, and it must come from **your record**, not from a
file the worker can read.

Re-running this command refuses with `deployment_key_already_exists` and does not
touch the existing key. That is the correct behaviour: regenerating would orphan every
attestation already issued.

### 5b.2 Owner: publish the trust anchor the worker may read

```powershell
.\$venv\Scripts\python.exe -m term1_ai_worker.d4r1_deployment_keys_cli key anchor `
    --key-dir    "E:\CAI-URC-Final-01\deployment-key" `
    --anchor-path "E:\CAI-URC-Final-01-Ops\secrets\deployment_attestation_trust_anchor.json" `
    --pinned-by  "<sha256 of the governance document that records this key>"
```

`--pinned-by` is a **citation, not a check**: nothing in the worker can read that
document to confirm the digest is honest, and the code says so. What makes a replaced
anchor detectable is the key id you pin in 5b.5.

### 5b.3 Owner: attest the artifact (the only step that uses the original key)

The activation grant must already be live (Phase B, decision 1), and the signed admission
must already exist (Phase B, decision 2). This command re-runs the whole historical
verification chain in the **owner's** process and then signs a statement about it.

```powershell
.\$venv\Scripts\python.exe -m term1_ai_worker.d4r1_deployment_keys_cli attest `
    --source-root        "E:\CardioAssist-URC-R2-c9ddb3c" `
    --expected-commit    "<the approved commit SHA>" `
    --admission-path     "E:\CAI-URC-Final-01-Ops\admission.json" `
    --bundle-dir         "E:\CardioAssist_AI_GitHub_Starter\data\experiments\cai_real_cleveland_d047_20261027T070610Z_deffa577" `
    --trusted-local-root "E:\CardioAssist_AI_GitHub_Starter\data\experiments" `
    --hmac-key-path      "$env:LOCALAPPDATA\CardioAssistAI\local_bundle_hmac_v1.key" `
    --key-dir            "E:\CAI-URC-Final-01\deployment-key" `
    --deployment-id      "<this deployment's canonical UUID>" `
    --attestation-path   "E:\CAI-URC-Final-01-Ops\attestation.json"
```

Phrase:

```
I authorize this deployment attestation for the restricted educational worker on this local deployment only.
```

Expected: `ATTESTATION_WRITTEN=...`, `SIGNER_KEY_ID=<16 hex>`, `PRODUCER_KEY_ID=<16 hex>`,
`CAPTURED_FILE_COUNT=6`. It never prints the key and never deserializes the model.

### 5b.4 Owner: stage the attested bytes read-only

```powershell
.\$venv\Scripts\python.exe -m term1_ai_worker.d4r1_deployment_keys_cli stage `
    --attestation-path "E:\CAI-URC-Final-01-Ops\attestation.json" `
    --anchor-path      "E:\CAI-URC-Final-01-Ops\secrets\deployment_attestation_trust_anchor.json" `
    --bundle-dir       "E:\CardioAssist_AI_GitHub_Starter\data\experiments\cai_real_cleveland_d047_20261027T070610Z_deffa577" `
    --staging-root     "E:\CAI-URC-Final-01-Ops\staging\worker"
```

`stage` copies **only** bytes whose digests appear in a verified attestation. If the
source changed since 5b.3 it refuses with `source_changed_since_attestation:<file>` and
copies nothing.

### 5b.5 Worker: verify offline, then start the restricted role

Verification first, as the worker, without starting anything:

```powershell
.\$venv\Scripts\python.exe -m term1_ai_worker.d4r1_deployment_keys_cli verify `
    --attestation-path  "E:\CAI-URC-Final-01-Ops\attestation.json" `
    --anchor-path       "E:\CAI-URC-Final-01-Ops\secrets\deployment_attestation_trust_anchor.json" `
    --staging-root      "E:\CAI-URC-Final-01-Ops\staging\worker" `
    --commit            "<the approved commit SHA>" `
    --tree              "<the approved tree SHA>" `
    --deployment-id     "<this deployment's canonical UUID>" `
    --expected-key-id   "<PUBLIC_KEY_ID from 5b.1, typed from your record>"
```

Expected: `ATTESTATION_VALID=True`, `CLINICAL_USE_AUTHORIZED=False`,
`SERVING_ELIGIBILITY=RESEARCH_ONLY`, `VERIFIED_FILE_COUNT=6`.

Then launch it under its own account:

```powershell
.\delivery\term1-dashboard\windows\phase-c-launch.ps1 `
    -Role worker -RestrictedWorker `
    -OpsRoot "E:\CAI-URC-Final-01-Ops" -RepoRoot "E:\CardioAssist-URC-R2-c9ddb3c" `
    -WorkerPython "E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe" `
    -WorkerAccount ".\cai-a1-stage-worker" `
    -DatabaseUrl "sqlite:///E:/CAI-URC-Final-01/urc.sqlite3" `
    -DeploymentId "<this deployment's canonical UUID>" `
    -DeploymentKeyId "<PUBLIC_KEY_ID>" -ProducerKeyId "<PRODUCER_KEY_ID>"
```

Both pins are passed by you. Reading them out of the anchor would verify a file against
its own claim.

**Stop conditions.** Do not proceed on any of:

| Output | Meaning |
| --- | --- |
| `trust_anchor_pin_mismatch` | the anchor is not the key you pinned |
| `attestation_signature_invalid` | the document was modified after signing |
| `attested_byte_digest_mismatch:<file>` | the staged bytes are not the attested bytes |
| `attested_identity_pin_mismatch:<field>` | the artifact is not the approved one |
| `attested_producer_key_not_the_pinned_authority` | the attestation was issued after verifying under another key |
| `attestation_*_mismatch` | the attestation is for another revision, tree or deployment |
| `insecure_bundle_permissions` | the staging tree does not satisfy `strict_private` |

### 5b.6 What the restricted path does NOT prove

* It does not prove owner custody. A signature is a statement by a key holder.
* It does not prove the *manifest HMAC* on the worker's side. That check runs on the
  owner's side; the worker pins the producer key id so a claim issued under a different
  key is refused, but the HMAC itself is not recomputed here.
* It does not protect against an attacker who can rewrite the anchor, the attestation
  and every artifact byte consistently while holding no key. That is a filesystem
  custody question, which is why the worker needs read-only access and the anchor lives
  where it cannot write.
* It does not make the shared database safe against arbitrary behaviour by the worker.
  The educational worker is an **existing trusted completion writer** to that database;
  acknowledging that is part of the design, not a gap this path closes.

---

## 6. What this package deliberately does not do

* It does not issue an authorization. No phrase appears in any script, and a test
  enforces that.
* It does not create the deployment signing key. `key init` is a command you run, with
  a phrase you type; nothing generates a key on import, on a default path, or as a side
  effect.
* It does not transfer, copy or print the **original** HMAC key. The one command that
  reads it, `attest`, runs in your process and produces a signed statement, not a copy.
* It does not weaken `strict_private` and does not run the educational worker as the
  owner, Administrator or SYSTEM.
* It does not migrate, stamp, recreate or delete the prepared database. Phase A
  opens it with `mode=ro&immutable=1` and re-hashes it to prove it did not change.
* It does not touch `E:\CAI-A2-D4R4-Pass-01` or `E:\CAI-A2-D4R4-Integration`.
* It does not perform drive-wide ACL changes, `takeown`, or `/reset`.
* It does not claim native Windows acceptance from a POSIX test run.

---

## 6b. Updating from the R2 checkout (`c9ddb3c`) without losing anything

The owner's current checkout is `E:\CardioAssist-URC-R2-c9ddb3c` at commit `c9ddb3c`.
R4 changes **code only**. It does not change the database, the artifact, the original
key, the admission document, the activation grant, or any historical deployment.

Order matters. Do these in the order written.

```powershell
# 1. Confirm where you are, and that nothing is uncommitted.
cd E:\CardioAssist-URC-R2-c9ddb3c
git status --porcelain          # must print nothing
git rev-parse HEAD              # must be c9ddb3c...

# 2. Record the three things that must survive, BEFORE touching anything.
Get-FileHash -Algorithm SHA256 E:\CAI-URC-Final-01\urc.sqlite3
Get-FileHash -Algorithm SHA256 "$env:LOCALAPPDATA\CardioAssistAI\local_bundle_hmac_v1.key"
Get-FileHash -Algorithm SHA256 "E:\CardioAssist_AI_GitHub_Starter\data\experiments\cai_real_cleveland_d047_20261027T070610Z_deffa577\manifest.json"
```

The database hash must be `355893F6...988C9C`. If it is not, **stop**: you are not
looking at the prepared database, and the rest of this procedure does not apply.

```powershell
# 3. Fetch and check out the R4 revision, without a merge or a rebase.
git fetch origin
git checkout <the R4 commit SHA from the handoff record>

# 4. Prove nothing you must keep has changed.
Get-FileHash -Algorithm SHA256 E:\CAI-URC-Final-01\urc.sqlite3
Get-FileHash -Algorithm SHA256 "$env:LOCALAPPDATA\CardioAssistAI\local_bundle_hmac_v1.key"
Get-FileHash -Algorithm SHA256 "E:\CardioAssist_AI_GitHub_Starter\data\experiments\cai_real_cleveland_d047_20261027T070610Z_deffa577\manifest.json"
```

All three hashes must equal the values from step 2. `git checkout` does not touch any
of them — they live outside the repository — but verifying is how you know that,
rather than believing it.

```powershell
# 5. An existing ops root from an R3 attempt must NOT be reused: a stale admission,
#    token or audit line would make this run's evidence ambiguous. Move it aside.
Rename-Item E:\CAI-URC-Final-01-Ops E:\CAI-URC-Final-01-Ops.pre-r4

# 6. Re-run Phase A from the new checkout (README §2). It refuses if the ops root
#    still exists, which is the check that just told you step 5 was needed.
```

**What to expect that is genuinely new in Phase A:**

* it now prompts once per role for the layout verification, including `cai-dashboard`;
* `-HmacKeyDir` (and optionally `-HmacKeyFile`) are now mandatory inputs;
* the worker runtime must contain `cryptography`. If
  `E:\CAI-A2-Standalone-Runtime-4d8710b54e78` does not have it, Phase A stops with
  `RUNTIME_MISSING=cryptography` and says which role. Install it into **that** runtime;
  do not point the worker at the backend's venv, which would hand the worker the ML
  stack's authority boundary in the other direction.

```powershell
# 7. Only after Phase A says PHASE_A=OK, follow §5b to create the deployment key,
#    publish the anchor, attest, stage and verify.
```

**Rolling back** is symmetric: `git checkout c9ddb3c`, move the ops root aside again.
Nothing R4 writes goes inside the repository, the database, or the artifact directory.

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
  historical-deployment path outside an explicit prohibition;
* **R4:** no script passes a program to `python -c`; a skipped mandatory probe is a
  blocker rather than an `UNPROVEN` note; the per-role layout, runtime-closure and
  durable-read probes are all files, all run with `-I`, and all exit non-zero on a
  refusal;
* **R4:** the restricted worker path runs end to end on a synthetic real-shaped
  artifact against a genuinely activated database, and produces the same authenticated
  identity, the same governance declaration and the same prediction as the owner path
  holding the key (116 tests across four R4 suites, with mutations applied to confirm
  the assertions are load-bearing).

Not executed here, and therefore unproven: every native Windows check, the kernel
`AccessCheck` probe, real account isolation, the DACLs, the dashboard rendering, the
genuine model execution and the native Tesseract OCR. Those are the owner's.

---

## 8. Known gaps this package does not close

* **The worker's key access is resolved by substitution, not by elimination** (§5,
  §5b). The restricted path never holds the key, but it also does not recompute the
  manifest HMAC. What it does instead is verify an owner signature and pin the producer
  key id. That is a different shape of evidence, and it is described as such.
* **A trust anchor is a file.** An attacker who can rewrite the anchor, the attestation
  and the artifact bytes consistently is outside what this path can detect. The worker
  needs read-only access and the anchor must live where it cannot write; that is a
  filesystem control, not a cryptographic one.
* **The educational worker is an existing trusted completion writer.** The shared
  database is not protected against arbitrary behaviour by that writer, and §5b.6 says
  so rather than implying otherwise.
* **`run_backend.py` opens the prepared stage for any local process that can read
  the ops root.** The selection is a constructor argument, not an authorization, and
  it is treated that way: the durable activation, publication, OCR and Patient B
  gates remain the authorities.
* **The dashboard has no automated visual acceptance.** It is a browser item.
* **Phase C does not verify that an assessment executed.** That is Phase D, by
  design, because `LISTENED` is not execution.
