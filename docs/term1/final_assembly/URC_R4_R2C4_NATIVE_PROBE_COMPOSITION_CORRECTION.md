# URC R4-R2C-4 — Final Native Probe Composition Correction

**Checkpoint** R4-R2C-4 · **Branch** `arena/4cda2423-cardioassist-ai`
**Entry** `eaec654570183bf1b7e089f2ff00032fd3b09363` / tree `528907bead95f09ba91275033cd2ef54c7938bf8`
**Code commit** `c1758600a5f782bc0cc3f58828ceab451625077a` / tree `30b0ec57159e2af7cb4d4ec8b2d6b740136d0fe7`

The container-policy reconciliation is accepted within its implementation scope. This
checkpoint does not reopen it. It corrects the composition of the one native control that
policy depends on: `probe_container_traversal.py`, invoked by Phase A.

That probe is the only evidence in the deployment that traverse rights are not authority.
It could not have produced that evidence. Each of the four defects below is silent on
POSIX, silent to a Python-level assertion, and — in the failure direction that matters — it
makes the probe **report success**. No architecture, no feature, no new capability.

---

## F01 — The negative control did not exist yet

**Defect.** Phase A passed `$Canonical.deployment_key_dir` to `--denied`. That directory is
constructed by **Phase B** (`phase-b-authorize.ps1:723`); Phase A never creates it. The
probe validates its arguments before impersonating, so a Phase A run stopped at
`resource_absent` — before a single assertion about the container.

A negative control is only a control if the resource is **there** and the denial happens
**now**. Pointing at a future artifact tests nothing, and would have looked like a refusal.

**Correction.** The denied target is `$ProbePayload`
(`$ProbeRoot\probe-payload.txt`), which Phase A creates at line 928 and ACLs at 953–955:
`READ_ONLY` for the worker, `NO_ACCESS` for every other role. It is disposable, it exists
before the probe runs, and its own DACL **is** the denial under test. No signing key and no
authority artifact is created early to manufacture a control.

Ordering is asserted, not assumed: definition at 928 precedes use at 1568. The same run now
also passes `--role worker`, since the probe requires it (F04).

---

## F02 — Directory handles were opened with the wrong semantics

**Defect.** `_create_file` called `CreateFileW(..., OPEN_EXISTING, 0, None)` for every
path, including directories. A directory **cannot** be opened without
`FILE_FLAG_BACKUP_SEMANTICS`; the call fails with `ERROR_ACCESS_DENIED` regardless of
permission.

The probe would then have "proved" that every role is denied mutation on every container
directory by measuring its own argument list. The failure mode is a **false pass**, which is
the worst kind here: `CONTAINER_WRITE` and `DESCENDANT_WRITE` are exactly the checks that
must be denied, so a manufactured denial satisfies them.

**Correction.** `FILE_FLAG_BACKUP_SEMANTICS = 0x02000000` is supplied when `path.is_dir()`,
and 0 otherwise. `FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000` is named as well, so that
following a junction out of the container is visibly a different question from traversing
into it.

---

## F03 — Every failed open counted as proof of denial

**Defect.** The old check was `if not opened`. Under that rule a mistyped path
(`ERROR_FILE_NOT_FOUND`), a stale handle, an invalid argument, and a sharing violation all
became "denied". `ERROR_SHARING_VIOLATION` is the clearest inversion: it means the request
was **authorized** and then conflicted with another open handle.

**Correction.** Classification is explicit.

| Error | Meaning | Classification |
| --- | --- | --- |
| 5 `ERROR_ACCESS_DENIED` | security check refused | `DENIED` |
| 1314 `ERROR_PRIVILEGE_NOT_HELD` | privilege the request needs is absent | `DENIED` |
| 2 `ERROR_FILE_NOT_FOUND` | resource absent | `INCONCLUSIVE:resource_absent` |
| 3 `ERROR_PATH_NOT_FOUND` | path absent | `INCONCLUSIVE:path_absent` |
| 32 `ERROR_SHARING_VIOLATION` | authorized, then conflicted | `INCONCLUSIVE:sharing_violation_not_a_denial` |
| 87 `ERROR_INVALID_PARAMETER` | probe asked wrongly | `INCONCLUSIVE:invalid_argument` |
| 6 `ERROR_INVALID_HANDLE` | handle invalid | `INCONCLUSIVE:invalid_handle` |
| anything else | not understood | `UNEXPECTED(winerr=N)` |

`_create_file` and `_list_directory` return `(outcome, error)` strings rather than a
boolean. Any `INCONCLUSIVE` or `UNEXPECTED` outcome sets `CONTAINER_TRAVERSAL=INCONCLUSIVE`
and exits **2**: a question that could not be answered is not a pass.

**Strengthened in the same breath.** Mutation denial was verified only on the
**fully-denied** target. That leaves the authorized descendant — the resource the role can
actually reach — unexamined. `DESCENDANT_{WRITE,APPEND,DELETE,WRITE_DAC}` are now checked
on the read-only descendant. Traversal that reaches a file must not be readable as
authority over it; that is the whole proposition.

---

## F04 — The evidence did not say which role it was about

**Defect.** A run tested the worker's account and its verdict read
`CONTAINER_TRAVERSAL=PASS` — indistinguishable from a statement about all four roles. One
account's result, recorded as though it settled four, is how a single-role control becomes a
deployment-wide claim that nobody tested.

**Correction.** `--role` is **required**. The subject is printed before any observation
(`PROBE_SUBJECT_ROLE`, `PROBE_SCOPE=single_account`), every observation line carries
`role=<role>`, every verdict carries it, and the JSON record carries `role`, `scope` and
`isolation_acceptance_claimed: False`. The pass line reads:

```
NATIVE_ISOLATION_ACCEPTANCE=NOT_CLAIMED role=<role> scope=single_account
```

Phase A no longer records a bare `PASS`. It records
`PASS for the WORKER account only (single-account control)` and writes
`NATIVE_ISOLATION_ACCEPTANCE = NOT_CLAIMED (worker-only; each role needs its own run)`.
The refusal message now names `INCONCLUSIVE` so the owner is not sent looking for a
`FAILURE` line that does not exist.

---

## Evidence

Two files changed, plus their controls. The probe's behaviour was executed, not inspected,
against stubbed `CreateFileW` / `FindFirstFileW`:

| Scenario | Result |
| --- | --- |
| Correct host | exit 0, full observation list, `NATIVE_ISOLATION_ACCEPTANCE=NOT_CLAIMED` |
| Every call returns `FILE_NOT_FOUND` | exit 2, `CONTAINER_TRAVERSAL=INCONCLUSIVE` |
| Descendant mutation allowed | exit 2, 4 `FAILURE=` lines |
| `ERROR_SHARING_VIOLATION` | exit 2, `INCONCLUSIVE` |
| `classify()` table, errors 5/1314/2/3/32/87/6/1/123 | `DENIED`/`DENIED`/5×`INCONCLUSIVE`/`UNEXPECTED`/`UNEXPECTED` |

`INCONCLUSIVE=` lines were counted against observations: 13 for 13. An earlier revision
printed and appended from the same helper, which duplicated every inconclusive record.

`test_urc_r4_r2c_native_preparation_controls.py` — **43 passed**. Seven controls are new or
rewritten for these four defects.

**Falsifier.** Against the entry revision `eaec654`'s probe and Phase A script, the same
file gives **9 failed / 34 passed**. Every one of the nine names a defect corrected here:

```
test_the_native_control_requires_mutation_to_be_DENIED
test_mutation_denial_is_checked_on_the_authorized_descendant_too
test_only_a_real_denial_counts_as_denial
test_an_inconclusive_result_is_not_a_pass
test_directory_handles_use_backup_semantics
test_the_evidence_names_the_role_it_tested
test_phase_a_tests_an_existing_disposable_negative_control
test_phase_a_does_not_claim_all_role_isolation_from_one_run
test_the_native_control_is_not_run_on_a_non_windows_host
```

The controls fail for the right reason: they fail on the old code and pass on the new one.

**Directly affected suites only** — 253 passed: `test_urc_r4_r2c_native_preparation_controls`,
`test_urc_r4_r2_cross_phase_contract`, `test_urc_r4_windows_scripts`,
`test_urc_owner_native_deployment_scripts`, `test_urc_r4_restricted_worker`.

No full regression campaign was run.

---

## Preserved

`ai/filesystem_security.py` and `probes/check_ops_root_policy.py` are byte-identical to the
entry revision. The historical strict-private verifier, the original model, the original
HMAC key, the installed Git ACLs, the protected runtime arrangement and the operational
database separation are untouched. No Git ACE is granted; the only occurrence of
`Grant-RoleAccess` near Git in Phase A is the R2C-3 comment recording that it was removed.

No Windows-wide user right, group policy or historical ACL was modified. No mandatory
isolation control was disabled.

---

## The owner's Phase A command

Checkout this revision at `c1758600a5f782bc0cc3f58828ceab451625077a` / tree
`30b0ec57159e2af7cb4d4ec8b2d6b740136d0fe7` — e.g.
`E:\CardioAssist-URC-R2C4-c175860`. Elevated PowerShell. Phase A authorizes nothing.

```
$C = "E:\CardioAssist-URC-R2C4-c175860\delivery\term1-dashboard\windows\phase-a-prepare.ps1"

& $C `
    -RepoRoot                "E:\CardioAssist-URC-R2C4-c175860" `
    -WorkRoot                "E:\CAI-URC-Final-01" `
    -PreparedDatabase        "E:\CAI-URC-Final-01\urc.sqlite3" `
    -ExpectedDatabaseSha256  "355893F60960092DDCAA50388597E7714CE56A822A972608C1F690E280988C9C" `
    -ApprovedCommit          "c1758600a5f782bc0cc3f58828ceab451625077a" `
    -ApprovedTree            "30b0ec57159e2af7cb4d4ec8b2d6b740136d0fe7" `
    -BackendPython           "E:\CardioAssist-Term1-Shell\.venv\Scripts\python.exe" `
    -OcrPython               "E:\CardioAssist-Term1-Prototype\.venv\Scripts\python.exe" `
    -WorkerPython            "E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe" `
    -BundleRoot              "E:\CAI-URC-Final-01\cai_real_cleveland_d047_20261027T070610Z_deffa577" `
    -Tesseract               "C:\Program Files\Tesseract-OCR\tesseract.exe" `
    -BackendAccount          ".\cai-backend" `
    -OcrAccount              ".\cai-ocr" `
    -WorkerAccount           ".\cai-a1-stage-worker" `
    -HmacKeyDir              "$env:LOCALAPPDATA\CardioAssistAI" `
    -HmacKeyFile             "$env:LOCALAPPDATA\CardioAssistAI\local_bundle_hmac_v1.key" `
    -PreparedStageApplied
```

Validated by the repository's own checker, not by inspection:

```
$ python delivery/term1-dashboard/windows/deployment_contract.py `
    --check-command phase-a-prepare.ps1 `
    --supplied "RepoRoot,WorkRoot,PreparedDatabase,ExpectedDatabaseSha256,ApprovedCommit,ApprovedTree,BackendPython,OcrPython,WorkerPython,BundleRoot,Tesseract,BackendAccount,OcrAccount,WorkerAccount,HmacKeyDir,HmacKeyFile,PreparedStageApplied" `
    --ops-root "E:\CAI-URC-Final-01" --repo-root "E:\CardioAssist-URC-R2C4-c175860"
COMMAND_CONTRACT=PASS supplied=17 mandatory=12
```

`-DashboardAccount` remains deliberately omitted: the role is not provisioned, and its
absence is recorded as deferred rather than failed (R2C-2 F03).

**What to look for in the probe output.** `PROBE_SUBJECT_ROLE=worker`, 13 observation lines
each ending `role=worker`, then `CONTAINER_TRAVERSAL=PASS role=worker` and
`NATIVE_ISOLATION_ACCEPTANCE=NOT_CLAIMED`. Any line reading `INCONCLUSIVE:` is **not** a
denial and is **not** a pass — it means the control did not establish its claim, and the
phase will halt with `container_traversal_failed` rather than accept it.

---

## Status

| Limit | Value |
| --- | --- |
| `WINDOWS_NATIVE_ACCEPTANCE` | `OWNER_LOCAL_REQUIRED` |
| `NATIVE_ISOLATION_ACCEPTANCE` | `NOT_CLAIMED` (worker-only control) |
| `ORIGINAL_MODEL_MODIFIED` | `NO` |
| `ORIGINAL_KEY_REGENERATED` | `NO` |
| `OWNER_DATABASE_MODIFIED` | `NO` |
| `HISTORICAL_ACLS_MODIFIED` | `NO` |
| `CLINICAL_USE` | `NOT_AUTHORIZED` |
| `MERGE` | `HOLD` |

Publication is ordinary fast-forward. No force, no amend, no rebase of published history.
This checkpoint stops for Central review. The next step is native execution on the owner's
host, not further engineering.
