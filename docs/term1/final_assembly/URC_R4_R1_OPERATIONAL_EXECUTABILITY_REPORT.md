# URC-R4-R1 — Operational Executability

Section 12 report. Every claim below is labelled **EXECUTED** (a command ran here and the
result is quoted) or **UNPROVEN** (it is an owner procedure, and no machine here ran it).

Environment: a Linux container. There is no PowerShell and no Windows kernel here.
`WINDOWS_NATIVE_ACCEPTANCE=OWNER_LOCAL_REQUIRED` and `GENUINE_ORIGINAL_MODEL_IN_ARENA=NOT_RUN`
apply to every row that concerns native behaviour. Where kernel execution is unavailable,
this report states the native control that was implemented and the executable owner
procedure that exercises it — not a simulation of it.

---

## CHECKPOINT

`URC_R4_R1_OPERATIONAL_EXECUTABILITY`

## ENTRY_IDENTITY

| | |
|---|---|
| branch | `arena/4cda2423-cardioassist-ai` |
| entry commit | `a5dcd51125b7cd4fdf4686eaf2aee4eb2f56ab0c` |
| entry tree | `e9a1ae1654fe8b46767aa9249a174a478e4bda52` |

## PREVIOUS_ACCEPTED_COMPONENTS

R2 (owner checkout `c9ddb3c`, untouched by any R3/R4 script), R3, and R4 through
`a5dcd51`. The R4 components this checkpoint corrects rather than replaces:
`d4r1_deployment_attestation.py`, `d4r1_custodian_attestation.py`,
`d4r1_educational_activation.py`, `d4r1_educational_admission.py`,
`d4r1_deployment_keys_cli.py`, `windows_stage_security.py`.

---

## F01_RESTRICTED_LAUNCH_IMPLEMENTATION

**EXECUTED** (unit-level, stubbed Win32) — `tests/backend/c3/test_urc_r4_role_launch.py`, 14 tests.

`term1_ai_worker/d4r1_role_launcher.py` (new) and `launch_role.py` (new). The launch is a
real restricted process creation, not `Start-Process` under the owner:

```
RoleLaunchRequest(role, account, executable, arguments, working_directory,
                  environment, expected_sid, log_path)
```

1. **Validate.** Refuses `role_not_named`, `role_account_not_supplied`,
   `expected_sid_missing_not_a_name`, `expected_sid_invalid`, `executable_missing`,
   `working_directory_missing`, `secret_on_command_line:<name>`, `account_is_a_wildcard`.
   A secret named in the environment is checked for emptiness
   (`secret_variable_is_empty:<name>`); session variables that would leak the parent's
   context are refused by name (`session_variable_would_leak:<list>`).
2. **Create the job** with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` (0x2000).
3. **`CreateProcessWithLogonW`**, **suspended** (`CREATE_SUSPENDED`, 0x4), with
   `CREATE_UNICODE_ENVIRONMENT` (0x400) and `CREATE_NO_WINDOW` (0x8000000). Nothing runs
   before the identity is known.
4. **Verify identity by SID**: the new process's token SID must equal `expected_sid`
   exactly. No name comparison, no suffix wildcard. Refusal:
   `role_identity_is_not_the_expected_sid`.
5. **`AssignProcessToJobObject`** while still suspended, then the job must report ≥1
   process. Refusals: `job_object_assign_failed`,
   `job_did_not_report_the_suspended_process`.
6. **`ResumeThread`** must return 1. Refusal: `role_thread_resume_failed`.

Because the job is kill-on-close, the launcher **is** the supervisor: there is no way to
hand the job to another process without keeping a handle to it. `phase-c-launch.ps1`
starts it without `-Wait` for that reason.

**Readiness is bound to the launched process.** `Wait-ForOwnedListener` requires the
listening PID to equal the launched PID; a pre-existing listener on the same port is
refused with `listener_belongs_to_another_process:expected_pid=…:listener_pid=…`.

`ROLE_IDENTITY_VERIFIED_BY_SID` is printed by the launcher. No phase asserts ownership
after the fact (`Assert-ProcessOwner` / `is_running_as_owner` are absent, and a test
asserts their absence).

**UNPROVEN:** the `CreateProcessWithLogonW` path itself, on Windows. There is no kernel
here; the tests use `ctypes.Structure`-shaped stubs. The *implementation* is not missing —
the *native acceptance* is the owner's.

## F02_ACYCLIC_PHASE_SEQUENCE

**EXECUTED** — `tests/backend/c3/test_urc_r4_procedure_composition.py`, 44 tests.

The cycle: Phase A required a trust anchor, a deployment key and a populated staging tree,
all of which Phase B creates. A phase that requires its successor's output can never
complete, so the only way to run it was to create dummy files at those paths — which is how
a placeholder becomes a recorded authority artifact.

| Phase | Produces | Requires |
|---|---|---|
| **A1–A2** | candidate/database/runtime/account prerequisites; protected role dirs; disposable probe resources | the owner's machine |
| **A3** | role isolation on the real layout, incl. denial of the original private materials | A2 |
| **A4** | `phase-a-preparation-verdict.json` | A3 — and **nothing from B or C** |
| **B1** | `-Decision key-init`, `key-anchor` | A4 |
| **B2** | `-Decision activation`, `admission` | B1 |
| **B3** | `-Decision attest` | B2 |
| **B4** | `-Decision stage`, then `-Decision readiness` → `phase-b-execution-readiness.json` | B3 |
| **C** | native startup | B4's readiness record, **mandatory** |
| **D** | final acceptance | C |

**Distinct verdicts.** Phase A writes `record_kind="preparation_verdict"`,
`asserts_authorization=false`, `asserts_execution_readiness=false`,
`later_phase_artifacts="NOT_REQUIRED_BY_THIS_PHASE"`, and prints
`PREPARATION_VERDICT=PASS` / `EXECUTION_READINESS=NOT_ISSUED`. Phase B writes
`record_kind="execution_readiness"`, `asserts_authorization=true`.

**No B/C bypass.** `Assert-ExecutionReadiness` refuses
`execution_readiness_missing`, `_is_not_a_readiness_record`, `_asserts_no_authorization`,
`_is_for_another_deployment`, `_is_for_another_revision`. The gate is located as an
uncommented unconditional statement in the test, because a substring check was satisfied by
the function's own definition — a mutation showed that, and the test was rewritten.

**No dummy files as authority.** `-Decision readiness` does not decide from `Test-Path`.
Six `Test-Path` calls are satisfied by six placeholder files. Each artifact is **verified**:
the attestation against the anchor and the staged bytes through the same `verify` path the
worker uses at startup, and the staged tree against the custody policy it will be read
under.

**F06 correction:** mandatory roles (backend, ocr, worker) are separated from optional
(dashboard). `cai-dashboard` has never existed on the owner's machine; it is now reported
as `NOT_PROVISIONED (optional)` and gates nothing.

## F03_ROLE_ACCESS_SEMANTICS

**EXECUTED** — `ntfs_effective_access.py`, `verify_role_layout.py`; assertions in
`test_urc_r4_windows_scripts.py` and the composition suite.

Four explicit modes, and an unknown name is `AclPolicyRefused`:

| Mode | Grants | Forbids |
|---|---|---|
| `NO_ACCESS` | — | everything |
| `READ_ONLY` | read | `WRITE_LIKE_MASK` = 0 |
| `READ_WRITE` | read + `CREATE_OR_WRITE_CHILD_MASK` (incl. `FILE_DELETE_CHILD`) | `DELETE`, `WRITE_DAC`, `WRITE_OWNER`, `GENERIC_ALL` |
| `PROTECTED_EXECUTABLE` | read + execute | mutation |

Discrimination is asserted on real masks: `modify` (0x001201BF) passes `READ_WRITE` and
fails `READ_ONLY`; `read_execute` (0x001200A9) is the reverse. `GENERIC_EXECUTE` is
0x20000000 and `evaluate_access` raises `empty_ace_mask` for a zero mask.

The matrix covers backend/worker/OCR/dashboard × database file and directory (incl. SQLite
sidecars), private documents, per-role temp and logs, protected code and launchers,
interpreter and package closures, staged model and anchor, the original artifact, the
original HMAC key and the deployment private signing key.

**Kernel `AccessCheck` against the real role token is the mandatory path for native
acceptance.** The pure ACE classifier is supplemental. `verify_role_layout.py` exits
non-zero off Windows rather than producing a favourable verdict, and refuses to run at all
without a resolvable token.

## F04_COMPLETE_ATTESTED_STAGING

**EXECUTED** — `test_urc_r4_stage_admission_composition.py` (4 tests) and
`test_urc_r4_deployment_keys_cli.py` (30).

`cmd_stage` now copies **all** mandatory acceptance material including
`POST_RUN_ACCEPTANCE.json`, preserves artifact bytes and directory identity, binds and
validates the acceptance material via `ai.packaging._verify_post_run_acceptance`, refuses a
quarantined source (`source_bundle_quarantined_not_accepted`) or a staged artifact, captures
each source file **once** and writes those exact buffers (no hash-then-reopen), reverifies
the destination, never overwrites a populated stage (`staging_already_populated`), requires
an independently supplied public-key pin (a replacement anchor cannot self-authorize), and
does not re-sign the original manifest.

Refusal codes: `source_bundle_not_a_directory`, `attested_file_missing:<n>`,
`attested_inventory_mismatch:<n>`, `source_changed_since_attestation:<n>`,
`artifact_file_too_large:<n>`, `artifact_acceptance_marker_missing`,
`bundle_post_run_acceptance_mismatch`, `staged_byte_mismatch:<n>`,
`staged_acceptance_marker_mismatch`, `trust_anchor_pin_mismatch`.

## F05_RESTRICTED_STAGE_CUSTODY

**EXECUTED** — `d4r1_restricted_stage_custody.py` (new) + `test_urc_r4_restricted_worker.py`.

A separately scoped fail-closed policy for the restricted stage, reusing the accepted
`windows_stage_security` evaluator rather than re-implementing ACE arithmetic. Sealed
directory: worker `FRFX` 0x1200A9 PASS. Sealed file: worker `FR` 0x120089 PASS.

Refusals: `restricted_stage_worker_holds_forbidden_stage_mask`,
`_unauthorized_stage_principal`, `_owned_by_worker`, `_dacl_inherited`, `_dacl_absent`,
`PROTECTED`.

It does **not** authorize original private resource access and does **not** modify the
historical `strict_private` policy — a test asserts `0o077` and `_win32_verify_path_dacl`
are unchanged in `ai/filesystem_security.py`.

## F06_ACCOUNT_RUNTIME_PREREQUISITES

**EXECUTED** (script + tests) / **UNPROVEN** (account creation).

`provision-dashboard-account.ps1` (new): `plan | create | report`, `PRIVILEGE=ELEVATED`,
separate from every phase. Generates no password, resets none, adds no group, changes no
ACL, refuses to recreate an existing account, refuses the owner's own name
(`account_name_is_the_owner`), and reports `DASHBOARD_IDENTITY=NOT_ACCEPTABLE` if the
account is in Administrators — membership would silently defeat the separation the account
exists for. Phase A names it so the owner can find it and never invokes it.

The owner entry script verifies the worker's runtime dependency closure — `cryptography`,
`cryptography.hazmat.primitives.asymmetric.ed25519`, `sqlite3`, `pydantic`, `numpy`,
`joblib` — and on failure says explicitly **do not upgrade packages in place; prepare a new
protected runtime copy**. No arbitrary upgrade, no in-place edit of a protected historical
runtime.

## ACTUAL_STAGE_TO_RESTRICTED_ADMISSION_TEST

**EXECUTED** — `test_urc_r4_stage_admission_composition.py`, 4 tests.

`key init` → `key anchor` → `attest` → `stage` → `verify` →
`restricted_admitted_context`, driven through `cli.main` against the fabricated-real
fixture and a really migrated ACTIVE database. The staging directory is populated by the
**real** `stage` command, not by a fixture writer.
`authentication_path == "deployment_attestation"`. Tampering the staged model yields
`attested_byte_digest_mismatch:model.joblib`. Removing the acceptance marker yields
`EXIT_REFUSED`.

## PROCEDURE_COMPOSITION_TEST

**EXECUTED** — `tests/backend/c3/test_urc_r4_procedure_composition.py`, **44 tests**.

Real resources, real probes, real ordering — not source-string assertions:

* preparation needs no later-phase artifact (asserted on the phase, and the cycle is
  described in the test's own docstring so a reader sees *why*);
* a skipped mandatory probe blocks every dependent phase (`authority_handoff_probe_skipped`
  is a blocker, not an `UNPROVEN` note);
* every staging directory exists before an ACE is applied, and `Grant-RoleRead` refuses a
  missing path (`grant_target_missing`);
* CLI staging output is consumable by restricted admission (the F04 suite above);
* missing or tampered acceptance refuses; source substitution refuses; a replaced anchor
  refuses under an independent pin;
* READ_ONLY vs READ_WRITE correctly evaluated on real masks;
* restricted roles cannot modify protected resources;
* identity and environment reach the launch; no owner HMAC key reaches the worker;
* activation/publication/OCR boundaries still refuse unauthorized execution;
* no automatic authority grant; HMAC and asymmetric paths still agree;
* continuous workflow and supervisor intact.

**Mutation checks** — each defect was reintroduced, the suite run, and the tree restored:

| Reintroduced defect | Result |
|---|---|
| Phase A tests for a Phase B artifact again | CAUGHT |
| `Grant-RoleRead` no longer refuses a missing path | CAUGHT |
| the layout verifier stops deferring | CAUGHT |
| Phase B readiness decides from `Test-Path` only | CAUGHT |
| Phase C readiness gate commented out | CAUGHT |

The last one initially **MISSED**: the assertion searched for `Assert-ExecutionReadiness\n`,
which the function's own definition satisfies, so commenting out the call left the test
green while the mandatory gate was gone. The test now locates the call as a bare
uncommented unconditional statement. This is recorded because it is the kind of weakness
this checkpoint exists to find.

## WRONG_IDENTITY_PROCESS_CLEANUP

**EXECUTED** (stubbed) / **UNPROVEN** (native). `test_urc_r4_role_launch.py`.

On identity mismatch the launcher terminates the suspended process and its descendants
before anything runs — the process never resumes with the wrong identity. `phase-c-launch.ps1`
`Stop-RoleProcess` writes `<role>.stop`, waits for `ROLE_CLEANUP_COMPLETE=True`, then kills
only `launch_role.py*--role <n>` and fails if any `launch_role.py` survives. Stop is an
act, not a command-line pattern match. Job kill-on-close guarantees descendants die with
the supervisor.

## EXACT_BYTE_CONSUMPTION

**EXECUTED.** Each source file is captured **once** and those exact buffers are written;
there is no hash-then-reopen, so the bytes verified are the bytes staged. Reverified at the
destination (`staged_byte_mismatch:<n>`). Never overwrites a populated stage. The worker
consumes the attested bytes through a pinned read-only handle
(`open_pinned_readonly_handle` / `read_all_bytes_from_pinned_handle`), and the restricted
path deliberately avoids `from_verified_real_bytes` /
`verify_accepted_real_artifact_bytes`.

## INDEPENDENT_TRUST_ANCHOR_PIN

**EXECUTED.** `stage` requires an independently supplied public-key pin
(`trust_anchor_pin_mismatch`), so a replacement anchor cannot authorize itself.
`TrustAnchor.pinned_by` is never coupled to the manifest digest and
`expected_key_id=anchor.key_id` is never passed.

## ORIGINAL_HMAC_ACCESS_DENIED

**EXECUTED** (policy) / **UNPROVEN** (native). The worker holds nothing on the original
HMAC key; the owner entry script hashes it in place and names it in no role environment.
`phase-c-launch.ps1`'s restricted branch never assigns `CAI_HMAC_KEY_PATH`,
`CAI_ADMISSION_PATH` or `CAI_BUNDLE_DIR` — asserted on assignment, not on mention.

## HISTORICAL_HMAC_PATH

Unchanged. `strict_private` still uses its POSIX mask 0o077 and
`_win32_verify_path_dacl`. The new restricted-stage policy is a separate module scoped to
the staged tree.

## OWNER_ENTRY_SCRIPT

`delivery/term1-dashboard/windows/owner-entry.ps1` (new, 561 lines).

1. Verifies the installed R2 checkout is **unaltered**: HEAD must be the accepted commit and
   the working tree must be clean. A dirty accepted build is a **STOP**
   (`r2_checkout_modified`), because what is being verified must be what was accepted.
2. Resolves the reviewed revision (or takes it from the owner) and checks out the exact
   commit into a fresh tree **outside** R2 (`work_root_inside_r2` refuses otherwise).
3. Preserves the database and hash-checks it **including its WAL/journal sidecars**;
   refuses to copy an open database (`database_is_open`) and refuses to overwrite a
   diverged preserved copy (`preserved_database_differs`).
4. Preserves the original model by hash only (`OWNER_MODEL_MODIFIED=NO`). The HMAC key path
   must be **supplied** — the script will not guess it, because a wrong path would report a
   key as missing when it merely moved, and the key cannot be regenerated.
5. Reports accounts (absent mandatory accounts are STOPs; the optional dashboard is not) and
   the worker dependency closure.
6. **Stops** and prints the next command with its required privilege.

Exit codes: `0` complete, `2` a STOP, `3` a probe did not report. "Unknown" is never
reported as "fine". `NOTHING_HAS_BEEN_AUTHORIZED=True`, `ACCOUNT_CREATED=NO`,
`KEY_PROVISIONED=NO`, `ACTIVATION_GRANTED=NO`.

**UNPROVEN:** never executed. There is no PowerShell in this environment. It is parsed, and
its probes are executed separately.

## OWNER_FIRST_COMMAND

**STANDARD**, read-only, changes nothing (`-WhatIfOnly` changes literally nothing):

```powershell
& "E:\CardioAssist-URC-R4-R1\repo-<sha12>\delivery\term1-dashboard\windows\owner-entry.ps1" -WhatIfOnly
```

Then, without `-WhatIfOnly`, the same command creates the fresh checkout and preserves the
database/model. The first **ELEVATED** command it prints is `phase-a-prepare.ps1`, which
creates directories and applies ACEs and authorizes nothing. Creating the dashboard account
is ELEVATED and separate, and is not the first command.

## NATIVE_WINDOWS_EVIDENCE=OWNER_LOCAL_REQUIRED

No Windows kernel ran anything in this checkpoint. No simulated process creation or
simulated ACL is reported as native evidence. The native controls are implemented and the
owner procedure is executable; the acceptance is the owner's to produce.

## FOCUSED_REGRESSION

**EXECUTED.**

| Suite | Result |
|---|---|
| `test_urc_r4_procedure_composition.py` | 44 passed |
| `test_urc_r4_windows_scripts.py` | 47 passed |
| `test_urc_owner_native_deployment_scripts.py` | 33 passed / 6 skipped |
| `test_urc_r4_role_launch.py` | 14 passed |
| `test_urc_r4_stage_admission_composition.py` | 4 passed |
| `test_urc_r4_restricted_worker.py` | 13 passed |
| `test_urc_r4_deployment_keys_cli.py` | 30 passed |
| `test_urc_r4_attestation_controls.py` | 36 passed |
| `test_urc_r4_owner_worker_handoff.py` | 7 passed |
| **R4 focused total** | **228 passed / 6 skipped** |

Unrelated thousands were not rerun.

## CONTINUOUS_WORKFLOW

**EXECUTED.** `test_workflow.py` + `test_integrated_verification_entrypoint.py` — 27 passed.
`tests/experiments/test_term1_d4r1_application_workflow.py` — 30 passed. The supervisor and
the continuous workflow are intact.

## INTEGRATED_VERIFIER

**EXECUTED** — `scripts/verify_term1_integrated.py` run on this revision:

```
=== summary ===
  PASS  sources: branch, HEAD, tree, source identities
  PASS  migration: linear graph, single head, fresh upgrade
  PASS  preservation: populated predecessor carried forward
  PASS  parity: ORM/schema parity, C3 objects, dormant scaffold
  PASS  triggers: complete inventory; missing/modified/unexpected refuse
  PASS  barrier: unconditional result-insert barrier
  PASS  startup: fail-closed startup on a mismatched database
  PASS  routes: 47 operations / 45 paths / 12 C3, 37-key contract
  PASS  contracts: review, doc-ack, follow-up, messages, notifications, history
  PASS  workflow: completion writer vs. C3 review transaction

10/10 areas passed
```

Its own suite (`test_integrated_verification_entrypoint.py`, 4 tests) also passes and is
included in the 27 above. `10/10` is the number of AREAS the verifier covers, not the number
of tests in its suite — stated precisely because the two are easy to confuse.

## OWNER_DATABASE_MODIFIED=NO

Not opened for write by anything here. The owner entry script copies it and hashes it; a
sidecar present means it is open, and copying it then is refused.

## ORIGINAL_MODEL_MODIFIED=NO

Hashed in place, never opened for write, never re-signed.

## ORIGINAL_KEY_REGENERATED=NO

Never regenerated. Regenerating the HMAC key would orphan every accepted digest.

## DEPLOYMENT_KEY_PROVISIONED=NO

`key init` was never run against the owner's key directory. In Arena the composition test
uses a disposable temporary key directory.

## EDUCATIONAL_ACTIVATION=NOT_AUTHORIZED

Unchanged. Activation still requires the durable `ActivationGate` and the owner's typed
phrase, which is never embedded in a script.

## OCR_AUTHORIZATION=NOT_GRANTED

Unchanged.

## PATIENT_DISPLAY_B=NOT_AUTHORIZED

Unchanged.

## CLINICAL_USE=NOT_AUTHORIZED

Unchanged. This is an educational, synthetic-input deployment.

## REMOTE_HEAD

`c75cd27a383195d195aa7a488b32067a4f99c8ff`

This is the **tested** revision: every count in FOCUSED_REGRESSION, CONTINUOUS_WORKFLOW and
INTEGRATED_VERIFIER was produced against it. The report you are reading is committed on top
of it as a documentation-only change, so the branch head is that later commit and the two
SHAs differ by exactly this file. Stated because a head that does not equal the tested
revision looks like a discrepancy otherwise.

## REMOTE_TREE

`799eead805e6bbbd99ae5408d8d38c07db235417` (tree of the tested revision above)

## REMOTE_PUBLICATION

Fast-forward `a5dcd51..c75cd27` to `origin/arena/4cda2423-cardioassist-ai`. **Non-force.**
Verified with `git ls-remote` after the push.

## MERGE=HOLD

Awaiting Central review. Not merged.

---

## Changed-path inventory, with the justification for each production change

| Path | Δ | Why |
|---|---|---|
| `term1_ai_worker/d4r1_role_launcher.py` | +470 new | F01. Real restricted launch by SID, contained before it runs. `run_process_with_logon` is synchronous and cannot launch a long-lived server, so a separate launcher was required. |
| `delivery/…/windows/launch_role.py` | +173 new | F01. The launcher's supervisor entry point; prints the role contract and `REFUSED=` / `LAUNCH_NOT_RUN`. |
| `delivery/…/windows/phase-c-launch.ps1` | +598/−205 | F01/F02. Every role through the logon launcher; environment declared per role rather than inherited; readiness bound to the launched PID; stop is an act; `Assert-ExecutionReadiness` added and made mandatory. |
| `delivery/…/windows/phase-a-prepare.ps1` | +174/−? | F02/F06. Mandatory vs optional roles; all directories created before any ACE; `Grant-RoleRead` refuses a missing path; the report becomes a preparation verdict that asserts no authorization; `--repo-root` passed to the probe. |
| `delivery/…/windows/phase-b-authorize.ps1` | +227 | F02. Five new decisions, each running the real CLI; readiness verifies artifacts rather than testing for their existence; the stage decision re-reads the tree it sealed. |
| `delivery/…/windows/probes/verify_role_layout.py` | +563/−? | F02/F03. Per-role verification, phase ownership of each object, `DEFERRED_TO_PROVISIONING`, and a real `sys.path` fix — it previously worked only when cwd happened to be the package root. |
| `delivery/…/windows/probes/verify_staged_tree.py` | +125 new | F05. Re-reads the tree Phase B sealed. Applying an ACE and verifying the boundary holds are different claims. |
| `delivery/…/windows/provision-dashboard-account.ps1` | +167 new | F06. The fourth identity as a deliberate, elevated, separate decision; no password generated or reset, no group, no ACL. |
| `delivery/…/windows/owner-entry.ps1` | +561 new | Deliverable 8. The one command: verify R2 unaltered, obtain the reviewed revision, preserve DB and model, report prerequisites, stop. |
| `delivery/…/windows/ntfs_effective_access.py` | +167 | F03. The four explicit access modes with enforced masks. |
| `term1_ai_worker/d4r1_restricted_stage_custody.py` | +289 new | F05. The separately scoped stage policy, reusing the accepted evaluator. |
| `term1_ai_worker/d4r1_restricted_admission.py` | +120 | F04/F05. Stops applying `strict_private` to the stage — a policy the worker could never satisfy — and applies the restricted-stage custody instead. |
| `term1_ai_worker/d4r1_deployment_keys_cli.py` | +173 | F04. Complete attested staging, exact-byte capture, independent pin, no re-signing. |
| `term1_ai_worker/d4r1_educational_worker.py` | +5 | F04. `restricted_admitted_context` wiring for the composed path. |

Test paths and doc paths are omitted from the justification table; they are visible in
`git diff --stat a5dcd51..c75cd27`.

---

## Defects found and fixed in this checkpoint

1. **The phase cycle** (F02). Phase A required its successor's output; running it required
   dummy authority artifacts.
2. **Readiness decided by existence** (F02). Six `Test-Path` calls, satisfied by six
   placeholders.
3. **The seal was asserted, not verified** (F05). `-Decision stage` named a probe in a
   comment and then stopped.
4. **`verify_role_layout.py` could not import itself.** Its `sys.path` was computed from
   `probes/` only, so it worked solely when cwd was the package root; and under `-I`, which
   the phase scripts use, neither `ai` nor `term1_ai_worker` was importable
   (`ModuleNotFoundError: No module named 'ai'`). Because the phase script only checked the
   exit code, a failed import was indistinguishable from a layout violation.
5. **A vacuous ordering assertion.** The Phase C gate test matched the gate's own
   definition, so commenting out the call left it green. Found by mutation, fixed, and
   recorded here.
6. **Three over-literal older assertions** narrowed to the property they protected: the
   `-m` check now resolves whether a target has a real `__main__` instead of matching a name
   allowlist (the key CLI has one and is a reviewed entry point); the `$LASTEXITCODE` rule
   applies only where a native command runs; `Stop-Here` is recognised as a terminating
   guard.

## Evidence class

Contract verification on fabricated content over disposable databases. The genuine
original model was not run here. Native Windows acceptance is the owner's.
`GENUINE_ORIGINAL_MODEL_IN_ARENA=NOT_RUN`.
`WINDOWS_NATIVE_ACCEPTANCE=OWNER_LOCAL_REQUIRED`.

## Standing limits, restated

* The educational worker remains a trusted database completion writer. Nothing here
  protects against arbitrary malicious behaviour by that writer.
* No account is created and no password is reset automatically, at any point.
* No ACL is proposed that would satisfy both worker read and `strict_private`; that pair is
  unsatisfiable, and the stage boundary is scoped separately instead.
* Confirmation phrases are typed by the owner. No script contains one.
