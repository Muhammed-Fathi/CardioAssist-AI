# URC R4-R2C — Minimal Operational Defect Correction

**Checkpoint** R4-R2C (second pass) · **Branch** `arena/4cda2423-cardioassist-ai`
**Entry** `f6e5ebded954090369ef981da10025dafb943969` / tree `7ca4642f0f7f2a5d2e8e8a3269c3151d3ae05db8`
**Code commit** `c8519a55740f62bbb28c2169be3bee04e80d41db` / tree `749ddb1bfc483201de40ce39e44fd7829d9a575f`

Four concrete defects stood between the published revision and a first owner-local
Phase A. Each one was invisible to a Python-level assertion and each would have stopped
the phase on Windows. The accepted R2C corrections are preserved; no architecture, no
feature, and no reopened component.

---

## F01 — Duplicate hashtable key in the layout manifest

**Defect.** Phase A's manifest literal declared `runtime_copies` twice — directory paths at
line 1277, interpreter paths at line 1310. A duplicate key in a PowerShell hashtable
literal is a **parse-time** error, so the phase could not start at all.

**Correction.** The two are genuinely different objects with different permissions, so they
are two keys:

| Key | Object | Permission |
| --- | --- | --- |
| `runtime_copies` | the TREE each interpreter lives in | `PROTECTED_EXECUTABLE` for the owner role |
| `protected_python` | the interpreter FILE inside it | `PROTECTED_EXECUTABLE` on the file |

**Evidence.** A control scans every hashtable literal in all four scripts. Against the
previous revision it reports `DUPLICATE_KEY runtime_copies at lines [1277, 1310]`; against
this one, `TOTAL_DUPLICATES=0`.

---

## F02 — ACL provisioning ran before construction

**Defect.** The protected-runtime grants sat at lines 945–970, the builder at 1172–1224.
Every branch tested for the destination first, so on a first run each one hit
`runtime_copy_missing`, provisioned nothing, and the phase continued to build the trees and
report a verdict on a layout whose executable ACLs had **never been written**.

**Correction.** An ACE can only be applied to an object that exists, so the block now
follows section A6c-2 — after each runtime is built and executed — and still precedes both
the manifest and the kernel probe.

**Evidence.** A control asserts `construction < builder invocation < first grant <
$ManifestPath`, and fails against the previous ordering.

---

## F03 — Verifier: optional role, and ancestor access

### The optional role

**Defect.** `dashboard_python:not_named` was recorded as a **failure** unconditionally,
although the dashboard identity is explicitly optional, Phase A declares `-DashboardAccount`
and `-DashboardPython` omittable, and records the role in `optional_unprovisioned_roles`.
The owner's documented configuration — a deployment with no fourth role — could never pass.
The verifier demanded more than the policy does.

**Correction.** Absence defers on the manifest's own `optional_unprovisioned_roles`. A
missing interpreter for a role that is **not** optional still fails, because that is a real
gap rather than an absent role.

### Ancestor access

**Defect.** The ancestor walk demanded `READ_ONLY` for **every** authorised role on **every**
ancestor of **every** reachable path — including another role's private subtree, which the
contract deliberately denies. It could only pass if the isolation policy were wrong.

**Correction.** Per role, from that role's own contract row, asking for **traverse** (the
actual need) rather than the ability to list. A path a role is denied is never walked on
its behalf. Traverse adds no mutation, so requiring it neither weakens a `NO_ACCESS` row
nor invents a grant.

### A pre-existing contradiction, surfaced rather than hidden

The ops root is verified `strict_private` — only the owner, SYSTEM and Administrators may
hold **any** allow mask — while **every** role-readable object lives beneath it. A role
cannot open anything under the ops root without traverse on it.

I confirmed with the repository's own verifier, executed on real masks:

```
A. ops_root as Phase A composes it                    ok=True
B. + traverse-only ALLOW for one restricted role      ok=False permissions
   Unauthorized principal 'S-1-5-...-1002' holds NTFS access mask 0x001000a0
C. + DENY all for role, then traverse ALLOW           ok=False permissions  (same)
```

So `check_ops_root_policy.py` **refuses** the ops root the moment a role is given traverse,
and the verifier **refuses** every role path while it is not. The two requirements are
jointly unsatisfiable: the owner cannot make both scripts pass on the same machine.

This is reported as `ops_root_not_traversable:container_policy_conflict` rather than a
generic missing right. **The destination is a recorded owner decision and is deliberately
NOT taken here** — the options are (a) a role-traversable container that is not
strict-private, or (b) per-role roots not beneath a private container. Both change accepted
policy.

---

## F04 — Git is not resolvable under the restricted PATH

**Defect.** The three roles run with `PATH=%SystemRoot%\system32;%SystemRoot%`. Git for
Windows installs `git.exe` under its own tree (`cmd\` or `mingw64\bin`), **not** into
system32. Every revision read — including the one `restricted_admitted_context` performs
before any artifact access — raised `FileNotFoundError` under the restricted account. A
path-scoped `safe.directory` cannot help: trust is irrelevant when the executable cannot be
found.

**Correction.**

- Phase A resolves Git as the **owner** with `Get-Command git -CommandType Application`,
  records `git_executable` and `git_directory`, and prints both.
- Phase B carries both through the readiness record; `READINESS_PATH_KEYS` is extended to 17.
- Phase C appends **exactly one** directory to the sanitized PATH and names the executable:

  ```
  $script:RolePath = "$env:SystemRoot\system32;$env:SystemRoot;$script:GitDirectory"
  CAI_GIT_EXECUTABLE = <recorded executable>
  ```

  Nothing else from the owner's PATH is inherited — widening it would have put an arbitrary
  toolbox in front of the worker to fix a single dependency.
- Phase A grants the three roles `PROTECTED_EXECUTABLE` on that directory **and** on the
  file, additively; the historical Git install's own ACL is not rewritten.
- An unresolvable executable is now a **distinct** refusal,
  `git_executable_unavailable:<path>:<error>`, instead of `revision_unavailable` — which
  sent the operator to inspect the checkout.

**Evidence, executed.**

| Scenario | Result |
| --- | --- |
| sanitized PATH `/nonexistent`, no override | `git_executable_unavailable:git:FileNotFoundError` |
| override pointing at a missing file | `git_executable_unavailable:/nonexistent/git.exe:FileNotFoundError` |
| sanitized PATH + `CAI_GIT_EXECUTABLE` set | `514208a…` resolved, read-only checkout |
| read-only checkout, normal PATH | HEAD/tree/clean all read |

---

## Verification

**Controls:** 11 added to `test_urc_r4_r2c_native_preparation_controls.py` (27 total in the
file). **9 of the 11 fail against the pre-correction code**, covering all four defects.

| Suite | Result |
| --- | --- |
| R2C controls + R2 cross-phase + windows scripts + owner-native + keys CLI | **245 passed**, 7 skipped |
| `tests/backend/c3` (full) | **781 passed**, 13 skipped |
| `tests/backend/c3/test_urc_operational_commands.py` at committed state | **29 passed** |

The 12 operational-command failures seen mid-work were the CLI's own
`working_tree_not_clean` gate refusing an **uncommitted** tree — verified by re-running at
the committed state.

**Honest limits.** No PowerShell executed here. The grammar used for the hashtable and
ordering checks is an **alternative parser**, not the Windows PowerShell parser; the actual
Windows parser is exercised owner-locally. No kernel `AccessCheck` ran — the ACE evaluator is
supplemental. `WINDOWS_NATIVE_ACCEPTANCE=OWNER_LOCAL_REQUIRED`.

---

## The owner's Phase A command (corrected)

Checkout `E:\CardioAssist-URC-R2C-c8519a5` at
`c8519a55740f62bbb28c2169be3bee04e80d41db` / tree `749ddb1bfc483201de40ce39e44fd7829d9a575f`.
Elevated PowerShell. Phase A authorizes nothing.

The two errors in the previous handoff are corrected: the revision is **`c8519a5`**, not
`514208a`, and the key is **`local_bundle_hmac_v1.key`**, not `hmac.key` — the name the
repository's own resolver produces (`ai/packaging.py`, `_default_local_signing_key_path`).

```
$C = "E:\CardioAssist-URC-R2C-c8519a5\delivery\term1-dashboard\windows\phase-a-prepare.ps1"

& $C `
    -RepoRoot                "E:\CardioAssist-URC-R2C-c8519a5" `
    -WorkRoot                "E:\CAI-URC-Final-01" `
    -PreparedDatabase        "E:\CAI-URC-Final-01\urc.sqlite3" `
    -ExpectedDatabaseSha256  "355893F60960092DDCAA50388597E7714CE56A822A972608C1F690E280988C9C" `
    -ApprovedCommit          "c8519a55740f62bbb28c2169be3bee04e80d41db" `
    -ApprovedTree            "749ddb1bfc483201de40ce39e44fd7829d9a575f" `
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
    --ops-root "E:\CAI-URC-Final-01" --repo-root "E:\CardioAssist-URC-R2C-c8519a5"
COMMAND_CONTRACT=PASS supplied=17 mandatory=12
```

`-DashboardAccount` is deliberately omitted: the dashboard role is not provisioned, and
naming an account that does not exist fails at lookup rather than at the decision. After
F03, its absence is recorded as deferred rather than failed.

**Expected outcome:** `PREPARATION_VERDICT=PASS` with
`EXECUTION_READINESS=NOT_ISSUED`, a populated `runtime_copies` sub-table, and
`GIT_EXECUTABLE` / `GIT_DIRECTORY` recorded.

**It will also report the ops-root conflict from F03.** That is expected until the owner
decides it; see that section. Do not "fix" it by weakening `check_ops_root_policy.py`.

---

## Status

| Limit | Value |
| --- | --- |
| `WINDOWS_NATIVE_ACCEPTANCE` | `OWNER_LOCAL_REQUIRED` |
| `GENUINE_ORIGINAL_MODEL_IN_ARENA` | `NOT_RUN` |
| `ORIGINAL_MODEL_MODIFIED` | `NO` |
| `ORIGINAL_KEY_REGENERATED` | `NO` |
| `OWNER_DATABASE_MODIFIED` | `NO` |
| `CLINICAL_USE` | `NOT_AUTHORIZED` |
| `MERGE` | `HOLD` |

Publication is ordinary fast-forward. No force, no amend, no rebase of published history.
