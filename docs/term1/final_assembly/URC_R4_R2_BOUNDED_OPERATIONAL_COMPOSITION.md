# URC-R4-R2 — Bounded Operational Composition Correction

Every claim is labelled **EXECUTED** (a command ran here, result quoted), **PARSED**
(a script's parameters or call site was parsed; no PowerShell ran) or **UNPROVEN** (an
owner procedure; no machine here ran it).

`WINDOWS_NATIVE_ACCEPTANCE=OWNER_LOCAL_REQUIRED` and
`GENUINE_ORIGINAL_MODEL_IN_ARENA=NOT_RUN` apply to every row concerning native behaviour.

---

## 1. Entry identity

| | |
|---|---|
| branch | `arena/4cda2423-cardioassist-ai` |
| entry HEAD | `7c07338a58dbfcdaa705892fb8eb9a111c4aa085` |
| entry tree | `5cd7ef11014d58b5cfbeb9a72404b13c4d815d07` |

Verified before any change: `git rev-parse HEAD` and `HEAD^{tree}` matched, the working
tree was clean, and `origin` was at the same commit. **EXECUTED.**

## 2. Publication process deviation

`PUBLICATION_PROCESS_DEVIATION=FORCE_WITH_LEASE_USED_IN_R4_R1`

Recorded, **not repaired**. Rewriting published history to hide the deviation would be a
larger deviation than the one being recorded. The branch is preserved as it stands; this
checkpoint's publication is an ordinary fast-forward, and every future one will be.

## 3. The cause, stated once

Central found six defects. They are not six independent mistakes. They have one cause:

> **Provisioning and verification each carried their own copy of the access matrix, and
> each phase derived its own paths.**

Two copies of one fact drift. These drifted into mutual contradiction:

* Phase A granted the worker read on the ORIGINAL bundle, because
  `probe_worker_access.py --bundle $BundleRoot` needed the worker to read "the artifact".
* `verify_role_layout.py` simultaneously required `NO_ACCESS` on that same path for that
  same worker — correctly, because the worker is meant to consume an attested COPY.

Neither file was wrong about its own copy. The procedure could never pass, and the only
way anyone noticed was by reading two files side by side.

So the matrix, the layout and the phase parameter contracts now live in **one** module,
`delivery/term1-dashboard/windows/deployment_contract.py`:

| Consumer | Uses |
|---|---|
| `phase-a-prepare.ps1` | `Layout` (derived once), `ACCESS_MATRIX` (provisioned as modes) |
| `probes/verify_role_layout.py` | `ACCESS_MATRIX` + `mode_for` (checked, never restated) |
| `phase-b-authorize.ps1` | `Layout` (records canonical values in the readiness record) |
| `phase-c-launch.ps1` | `Layout` + the readiness record (never re-derives) |
| `owner-entry.ps1` | `PHASE_A_CONTRACT` (assembles and validates the first command) |
| the launcher check | `unsupplied_parameters` against the real function signature |

A contradiction is now a single edit that every consumer sees.

---

## F01_ORIGINAL_PRIVATE_ARTIFACT_DENIAL=IMPLEMENTED_NOT_NATIVE_VERIFIED

**The defect.** `phase-a-prepare.ps1` invoked `probe_worker_access.py --bundle
$BundleRoot` — requiring worker read on the ORIGINAL artifact — while
`verify_role_layout.py` required `NO_ACCESS` on it for the same role.

**The correction.**

1. The probe targets a **disposable** resource, `staging/worker/probe`, created and granted
   by Phase A. It is not the owner's artifact and nothing downstream depends on it.
2. The original bundle, the original key directory and the key file are **DENY** rows for
   every restricted role — a written `DENY` ACE, not reliance on absence, because absence
   inherits.
3. The original artifact's own ACLs are **not modified**. The denial is on objects this
   deployment owns; the artifact is protected by being outside the tree.
4. The probe is **mandatory**: exit 0 is the only pass; exit 2 (refused) and exit 3 (not
   run) are `Add-Blocker` + `Stop-Phase`.
5. The probe now runs **after** provisioning. It previously ran before any directory
   existed, so it would have refused with "path missing" — correctly — and that refusal
   would have been recorded as a probe failure rather than as the ordering bug it was.

**Load-bearing control.** The bundle denial and preparation acceptance are both rows of one
matrix, so a layout satisfying one satisfies the other by construction. Asserted directly,
and proven by a falsifying control (below).

**UNPROVEN:** the kernel `AccessCheck` itself. No Windows here.

## F02_ACTUAL_ROLE_PROVISIONING=IMPLEMENTED_NOT_NATIVE_VERIFIED

**The defect.** Phase A created directories, made the ops root owner-private, and granted
RX on two staging sub-trees. The verifier required fourteen objects. The gap could only
produce a failure — and the natural response to that failure is to loosen the verifier,
which is why Central's instruction "a verifier must follow actual correct provisioning" is
the operative one.

**The correction.** `Grant-RoleAccess -Path -Account -Mode` provisions every row:

| Object | backend | ocr | worker | dashboard |
|---|---|---|---|---|
| documents | **RW** | **RO** | none | none |
| runtime (own) | **RW** | **RW** | **RW** | **RW** |
| runtime (others) | deny | deny | deny | deny |
| launchers | **RX** | **RX** | **RX** | none |
| database file + directory | **RW** | none | **RW** | none |
| worker token | **RO** | none | **RO** | none |
| code / interpreters | **RX** | **RX** | **RX** | **RX** |
| staging (own) | none | **RO** | **RO** | none |
| probe resource | none | none | **RO** | none |
| staged tree, anchor | — | — | **RO** | — |
| original bundle, keys, deployment key | deny | deny | deny | deny |

`RW` is `M` (Modify), not `F`: a role with FULL could rewrite its own DACL and remove the
restriction. Denials are explicit `icacls /deny` ACEs. Inheritance flags are set from the
object's own kind — `(OI)(CI)` for a directory, nothing for a file, because `icacls`
rejects inheritance flags on a file.

**OCR corrected to READ_ONLY.** The verifier required `READ_WRITE` on the document root for
OCR. The reviewed OCR worker scans a document and returns text; it never writes into the
store it read. Provisioning and verification both follow the reviewed policy.

**Two further contradictions were inside the verifier and are fixed there:**

* `launcher_root` was required **strictly private** (owner/SYSTEM/Administrators) **and**
  role-executable. A launcher the worker cannot execute cannot start the worker. The pair
  was unsatisfiable. The launcher row is now owner-mutable + roles-RX.
* `ops_root` was required strictly private while **every** role-readable object lives
  beneath it. On Windows a role cannot open `ops\staging\worker\x` without traverse on
  `ops`, so strict privacy on the root made every row below it unreachable. Ancestor
  traverse is now checked explicitly in its own `ANCESTORS=` section rather than smuggled
  in as a fifth mode.

**EXECUTED:** `READ_ONLY` and `READ_WRITE` are distinguished on real masks — `modify`
(0x001201BF) passes RW and fails RO; `read_execute` (0x001200A9) is the reverse; OCR with
Modify fails its READ_ONLY requirement.

## F03_GENERATED_WORKER_LAUNCHER=IMPLEMENTED_LAUNCHER_EXECUTED

**The defect.** `restricted_admitted_context` requires `custodian_sid` **keyword-only**.
The generated `run_worker_restricted.py` never passed it. Phase C dutifully set
`CAI_CUSTODIAN_SID`; nothing read it. The launcher would raise `TypeError` the instant the
worker account ran it — under the restricted account, with output going to a log file
nobody was watching.

**The correction.** `custodian_sid=_require("CAI_CUSTODIAN_SID")`, and the whole launcher is
verified against the real signature.

**The check is AST-based, not substring.** The first version searched the raw source and
reported `read_existing_local_signing_key` and `CAI_BUNDLE_DIR` as *present* — because the
launcher's docstring says, in words, that they are absent. A checker that cannot tell prose
from a call is checking whether someone wrote the word down.

**EXECUTED — the generated launcher is run, not inspected.** `test_urc_r4_r2_cross_phase_contract.py`
extracts the here-string exactly as Phase A emits it, writes it to disk, and executes it
against a recorder standing in for the context builder. The assertion is about the **call**:
every required keyword arrives, `custodian_sid` came from `CAI_CUSTODIAN_SID`, and
`staging_root` from `CAI_STAGING_ROOT`. R4-R1's equivalent called
`restricted_admitted_context` directly, which cannot detect a missing argument in a
generated file.

**The original HMAC key remains absent from the path**, asserted on code references (AST),
not on prose.

## F04_CANONICAL_STAGED_PATH=IMPLEMENTED_SINGLE_SOURCE

**The defect.** Phase B staged into `$OpsRoot\staging\worker\staged`. Phase C set
`CAI_STAGING_ROOT` to `$OpsRoot\staging\worker`. `restricted_admitted_context` resolves
`bundle_dir = Path(staging_root) / bundle_name`, so the worker looked for
`staging\worker\<bundle>` while the bytes were at `staging\worker\staged\<bundle>`. A
deterministic composition defect with no symptom until the worker started under the
restricted account.

**The correction.** `deployment_contract.Layout` derives every path once.
`staged_root = staging_root / "worker" / "staged"`, and `staged_bundle(name) =
staged_root / name`. Phase B:

* stages into `$Canonical.staged_root`;
* records the bundle name and the staged bundle path in `phase-b-stage-record.json`;
* writes the readiness record from `$Canonical`, carrying `staging_root`, `staged_root`,
  `bundle_name`, `staged_bundle`, `anchor_path`, `attestation_path`, `custodian_sid`,
  `deployment_key_id`, `producer_key_id`, `deployment_id`, `reviewed_commit_sha`,
  `reviewed_tree_sha`;
* **validates its own record against the contract** before announcing PASS — a record Phase
  C would reject cannot be issued.

Phase C reads every consumed path from that record and **never re-derives one**. It checks
the record names every required key, that every named path exists, that no required field
is empty, and that the staged bundle itself — not merely its root — is where the record
says.

**EXECUTED:** a trace of the real sequence confirms `stage writes == worker opens`, both
`.../staging/worker/staged/<bundle>`.

## F05_CHILD_LISTENER_READINESS=IMPLEMENTED_NOT_NATIVE_VERIFIED

**The defect (readiness).** Phase C called
`Wait-ForOwnedListener -ExpectedPid $workerRole.Pid` where that PID is the **supervisor**.
`worker_supervisor.py` spawns `run_worker.py` as a child and drains its stdout; it never
binds the port. The comparison could never succeed — a genuinely ready worker was reported
as "listener belongs to another process".

**The correction.** Readiness requires all of:

1. a listener exists — no listener means no readiness, not "probably fine";
2. the listener is **not** the supervisor;
3. the listener is a **child of that supervisor**;
4. the listener's SID equals the independently resolved worker SID;
5. the supervisor's own SID is the worker SID.

Child replacement stays valid: the worker is one-shot, so readiness is about the *current*
child. A refused claim, or no listener at all, triggers **actual contained cleanup**
(`Stop-RoleProcess`), so nothing keeps running under an identity nobody verified.

The rule lives in one function, `deployment_contract.readiness_defects`, which Phase C calls
through `--readiness-claim`. The tests exercise the same function, so there are not two
implementations.

**The defect (credential transport).** `Start-RoleProcess` started `launch_role.py` with
`-WindowStyle Hidden` and redirected output, then expected the owner to type into a
`getpass` prompt inside it. A hidden process with redirected output has no console to
prompt on; `getpass` would block or read EOF. The transport was unusable.

**The correction.** The password is read in the **phase script's own console** with echo
off into a `SecureString`, converted to an unmanaged BSTR for a single write, and written to
the launcher's **STDIN**; the BSTR is zeroed in `finally`. A pipe is:

* not a command line (no other process can read it from the process table),
* not an environment block (no child inherits it),
* not a file (nothing to leave behind),
* not a report.

The launcher reads exactly one line, refuses a terminal (`credential_must_arrive_on_stdin_not_a_terminal`),
refuses empty (`credential_missing_on_stdin`, `credential_is_empty`), and a line break is
refused rather than truncated (`credential_contains_a_line_break`) — truncation would
authenticate with a different password than the owner typed and report it as a wrong
password.

## F06_EXECUTABLE_OWNER_BOOTSTRAP=IMPLEMENTED_PARSED_NOT_NATIVE_VERIFIED

**The defect.** The report's first command pointed into a checkout that does not exist yet.
`owner-entry.ps1` printed a Phase A command containing `-OpsRoot` — which Phase A does not
declare — while omitting six of its eleven mandatory arguments. PowerShell rejects an
unknown parameter before the body runs, so it could not execute. It was never run here, so
nothing caught it.

**The correction.** The command is assembled from `PHASE_A_CONTRACT` and then **checked**
against it via `--check-command`. A command with a missing mandatory parameter or an unknown
one is **not printed** and the script fails — printing a broken first command is worse than
printing none.

The bootstrap now:

1. runs from the owner's existing state (`-WhatIfOnly` changes literally nothing);
2. verifies the R2 checkout **without changing it** — HEAD must be `c9ddb3c` and the tree
   clean; a dirty accepted build is a **STOP**;
3. obtains the exact reviewed commit into a fresh tree **outside** R2;
4. verifies **both** the commit and the tree (`-ApprovedTree` is refused if absent rather
   than left empty);
5. takes explicit original bundle and HMAC key paths — the key path is **supplied**, never
   guessed, because a wrong path reports a key as missing when it merely moved and the key
   cannot be regenerated;
6. preserves the accepted database and checks its hash against
   `355893F6...0988C9C`; a mismatch **STOPS**; WAL/journal sidecars mean the database is
   open, and copying it then is refused;
7. checks the real runtime dependencies (`cryptography` incl. the Ed25519 path, `sqlite3`,
   `pydantic`, `numpy`, `joblib`) and says what **not** to do on failure;
8. stops before any authorization, account creation, key generation or grant;
9. prints a complete, valid next command.

`NOTHING_HAS_BEEN_AUTHORIZED=True`, `ACCOUNT_CREATED=NO`, `KEY_PROVISIONED=NO`,
`ACTIVATION_GRANTED=NO`. Exit 0 complete, 2 STOP, 3 a probe did not report.

---

## CROSS_PHASE_RESOURCE_CONTRACT=EXECUTABLE

`tests/backend/c3/test_urc_r4_r2_cross_phase_contract.py`, **52 tests**.

The load-bearing assertion is bidirectional: each phase contract's declared parameters are
compared against that script's **parsed `param()` block**, in both directions. A parameter
the contract declares but the script does not accept is a command that cannot run; a
parameter the script declares but the contract does not know is a parameter `owner-entry`
could omit silently.

This test caught **its own author's error** while being written: the Phase B and Phase C
contracts initially declared `WorkRoot`, `PreparedDatabase`, `WorkerPython`, `StagedRoot`
and `ActivationPhrase`, none of which those scripts accept. The contracts were corrected to
reality — which is the direction that must hold.

## GENERATED_LAUNCHER_EXECUTION_TEST=EXECUTED

The generated here-string is extracted as Phase A emits it, written to disk, and run as a
script against a recorder. Asserted: every required keyword arrives, `custodian_sid` came
from `CAI_CUSTODIAN_SID`, `staging_root` from `CAI_STAGING_ROOT`, exit 0. This is
`executed`, not `parsed`: a missing keyword surfaces exactly as it would for the restricted
account.

## FALSIFYING_CONTROLS=7_OF_7_CAUGHT

Each concrete defect was reintroduced, the suite run, and the file restored (verified by
`git status`):

| Reintroduced defect | Result |
|---|---|
| Phase A probes the ORIGINAL bundle again | **CAUGHT** |
| worker granted read on the original bundle | **CAUGHT** |
| OCR document root back to READ_WRITE | **CAUGHT** |
| generated launcher drops `custodian_sid` | **CAUGHT** |
| Phase C re-derives the staging root | **CAUGHT** |
| readiness compared to the supervisor PID | **CAUGHT** |
| first command passes `-OpsRoot` | **CAUGHT** |

## FOCUSED_REGRESSION=EXECUTED

| Suite | Result |
|---|---|
| `test_urc_r4_r2_cross_phase_contract.py` | 52 passed |
| `test_urc_r4_procedure_composition.py` | 44 passed |
| `test_urc_r4_windows_scripts.py` | 47 passed |
| `test_urc_owner_native_deployment_scripts.py` | 33 passed / 7 skipped |
| `test_urc_r4_role_launch.py` | 14 passed |
| `test_urc_r4_stage_admission_composition.py` | 4 passed |
| `test_urc_r4_restricted_worker.py` | 13 passed |
| `test_urc_r4_deployment_keys_cli.py` | 30 passed |
| `test_urc_r4_attestation_controls.py` | 36 passed |
| `test_urc_r4_owner_worker_handoff.py` | 7 passed |
| **total** | **280 passed / 7 skipped** |

## CONTINUOUS_WORKFLOW=EXECUTED

`test_workflow.py` + `test_integrated_verification_entrypoint.py` — **27 passed**.
`tests/experiments/test_term1_d4r1_application_workflow.py` — **30 passed**.

## INTEGRATED_VERIFIER=EXECUTED

`scripts/verify_term1_integrated.py` on this revision:

```
PASS  sources / migration / preservation / parity / triggers / barrier /
      startup / routes / contracts / workflow
10/10 areas passed
```

`10/10` is the number of **areas**, not of tests.

---

## Owner sequence trace (run, not described)

| Ph | Resource | Exact path | Consumer | Permission | Mandatory parameters |
|---|---|---|---|---|---|
| A | ops root + role dirs | `E:\CAI-URC-R4-R1-Ops` | phase A | owner FULL | OwnerSid, WorkRoot |
| A | probe resource | `…\staging\worker\probe` | `probe_worker_access.py` | worker RX | WorkerAccount, BackendPython |
| A | document root | `…\documents` | backend / ocr | backend RW, ocr RX | — |
| A | launchers | `…\launchers` | backend/ocr/worker | RX | — |
| A | restricted launcher | `…\launchers\run_worker_restricted.py` | phase C worker | worker RX | CAI_CUSTODIAN_SID, CAI_STAGED_ROOT |
| A | worker token | `…\secrets\worker.token` | backend + worker | RX | CAI_TOKEN_PATH |
| A | runtime (per role) | `…\runtime\worker` | each role | own RW | TEMP, TMP |
| B | deployment key dir | `…\deployment-keys` | key init only | roles NO_ACCESS | KeyDir, typed phrase |
| B | trust anchor | `…\secrets\deployment_attestation_trust_anchor.json` | worker | worker RO | CAI_TRUST_ANCHOR_PATH |
| B | attestation | `…\attestation.json` | worker | worker RO | CAI_ATTESTATION_PATH |
| B | staged root | `…\staging\worker\staged` | stage writes | worker RO | CAI_STAGED_ROOT |
| B | readiness record | `…\phase-b-execution-readiness.json` | phase C | owner RO | all keys |
| C | worker listener | child of supervisor | owner | worker SID | worker port, child PID |

Boundary checks, all **EXECUTED** and passing:

```
OK  stage writes == worker opens: …\staging\worker\staged\<bundle>
OK  generated launcher supplies every required parameter, reads only supplied env names
OK  supervisor-as-listener refused
OK  child-as-listener accepted
OK  worker reads: probe_root, code_root, launcher_root, runtime_dirs,
                  database_path, sqlite_dir, staged_root, anchor_path, worker_token
OK  worker denied: original_bundle_root, hmac_key_dir, hmac_key_file,
                  document_root, deployment_key_dir
OK  original artifact + key: NO_ACCESS for every restricted role
TRACE=PASS
```

## OWNER_FIRST_COMMAND

**STANDARD.** Changes nothing (`-WhatIfOnly`):

```powershell
& "E:\CardioAssist-URC-R4-R1\repo-7c07338a58db\delivery\term1-dashboard\windows\owner-entry.ps1" -WhatIfOnly
```

Then the same command without `-WhatIfOnly`, which creates the fresh checkout and preserves
the database. All real owner paths are defaults:

```
-R2Checkout        E:\CardioAssist-URC-R2-c9ddb3c
-DatabasePath      E:\CAI-URC-Final-01\urc.sqlite3
-OriginalBundleRoot E:\CardioAssist_AI_GitHub_Starter\data\experiments\cai_real_cleveland_d047_20261027T070610Z_deffa577
-HmacKeyPath       $env:LOCALAPPDATA\CardioAssistAI\local_bundle_hmac_v1.key
```

**UNPROVEN:** never executed. There is no PowerShell here.

## OWNER_NEXT_COMMAND

The first **ELEVATED** command. Its exact form is printed by `owner-entry.ps1` after
`--check-command` accepts it; this is the same command, with the arguments Phase A requires:

```powershell
& "<fresh>\delivery\term1-dashboard\windows\phase-a-prepare.ps1" `
    -RepoRoot "<fresh>" `
    -WorkRoot "E:\CAI-URC-R4-R1" `
    -PreparedDatabase "E:\CAI-URC-Final-01\urc.sqlite3" `
    -ApprovedCommit "7c07338a58dbfcdaa705892fb8eb9a111c4aa085" `
    -ApprovedTree "5cd7ef11014d58b5cfbeb9a72404b13c4d815d07" `
    -BackendPython "E:\CardioAssist-Term1-Shell\.venv\Scripts\python.exe" `
    -OcrPython "E:\CardioAssist-Term1-Prototype\.venv\Scripts\python.exe" `
    -WorkerPython "E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe" `
    -BundleRoot "E:\CardioAssist_AI_GitHub_Starter\data\experiments\cai_real_cleveland_d047_20261027T070610Z_deffa577" `
    -HmacKeyDir "$env:LOCALAPPDATA\CardioAssistAI" `
    -HmacKeyFile "$env:LOCALAPPDATA\CardioAssistAI\local_bundle_hmac_v1.key" `
    -Tesseract "C:\Program Files\Tesseract-OCR\tesseract.exe" `
    -BackendAccount ".\cai-backend" `
    -OcrAccount ".\cai-ocr" `
    -WorkerAccount ".\cai-a1-stage-worker"
```

Validated against the contract: **missing = none, unknown = none** across 15 supplied
parameters (**EXECUTED**, by the same `--check-command` the script calls).
`cai-dashboard` is deliberately absent: it does not exist, and its absence is not a blocker.

---

## Defects found while building this (not in Central's six)

1. **`role-credentials.ps1` was called and never dot-sourced.** Phase C called
   `Read-RoleCredential` and `Write-CredentialToProcessStdin`; nothing loaded the file that
   defines them. The first launch would have failed with "not recognized". A general test
   now checks that every helper a phase calls is defined somewhere it loads.
2. **Phase A derived the probe path by hand** while the manifest took the contract's value
   — the same two-derivations defect, caught before it could do to the probe what it did to
   the staged root.
3. **The probe ran before the resource it examines existed**, so a correct refusal would
   have been misreported as a probe failure.

## Limits, restated

* The educational worker remains a **trusted** database completion writer. Nothing here
  protects against arbitrary malicious behaviour by that writer.
* No account is created and no password reset automatically, at any point.
* No ACL is proposed that satisfies both worker read and `strict_private`; that pair is
  unsatisfiable, and the stage boundary is scoped separately instead.
* Confirmation phrases are typed by the owner. No script contains one.
* No model retraining; no original bytes, key or database modified; no activation,
  admission, OCR grant or Patient B grant. Arena 1 and Arena 3 untouched.
