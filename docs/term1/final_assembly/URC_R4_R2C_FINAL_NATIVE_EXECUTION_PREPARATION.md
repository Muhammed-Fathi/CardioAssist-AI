# URC R4-R2C — Final Native Execution Preparation

> **SUPERSEDED for the owner command.** The revision and key path in the command near the
> end of this document are wrong: it names `514208a` and `hmac.key`. The corrected handoff
> is `URC_R4_R2C_MINIMAL_OPERATIONAL_DEFECT_CORRECTION.md`. The four corrections described
> below stand; only the invocation changed.

**Checkpoint** R4-R2C · **Branch** `arena/4cda2423-cardioassist-ai`
**Entry** `514208a432866ff4bf361a7601f9553adc8a59f3` / tree `469c5dece4fe9bbd6af46e9b260459aa57568f1b`
**Prerequisite** R4-R2B, published history, not reopened.

This checkpoint is a **bounded correction**. Four defects stood between the published
revision and a first successful owner-local execution. Runtime discovery is complete
(backend 3.11.9 / OCR 3.11.9 / worker 3.12.9) and is not repeated. The deployment
architecture is unchanged. No new capability was added.

---

## 1. Dependency policy reconciled with the owner's actual environments

**Symptom.** The runtime builder copied site-packages and then refused any interpreter
holding a package the role did not need. The owner's backend venv holds scikit-learn
1.6.1 and the OCR venv holds cryptography 50.0.2 — so a **correct** environment was
refused. Deleting them was not available: the pins are historical and must survive
byte-for-byte, and the instruction was not to modify historical environments.

**Diagnosis.** The refusal was answering the wrong question. The accepted authority
boundary is **not** "scikit-learn is not installed in the backend". It is "the application
process performs no model deserialization or inference", and it is already enforced by
**AST analysis** in `tests/backend/test_model_artifact_admission.py`, which refuses
top-level `pickle`/`joblib`/`sklearn`/`numpy`/`torch`/`onnxruntime` and the rest.
`backend/app/artifact_admission/__init__.py` states the same property in prose. A package
*installed* in a shared interpreter is not a package *imported* by the role's code.

So the probe was reporting a boundary violation that had not occurred, while the real
boundary was never asked about.

**Correction.** Two halves, and the second is the part that makes this a strengthening
rather than a relaxation:

1. `check_runtime.py`: `FORBIDDEN` → `NOT_REQUIRED`. Presence is recorded as
   `RUNTIME_NOT_REQUIRED_PRESENT=<name>` and is **informational**. Only a **missing
   required** module refuses (exit 4). The decision is factored into `evaluate()` so a
   control can execute it rather than infer it from text.
2. The real boundary is now asked, of the code, by
   `build_protected_runtime.py --attest-import-boundary`, which walks the **reachable**
   import graph. Walking every `.py` would flag the scientific worker's legitimate
   `numpy`/`sklearn`/`joblib` as a backend violation — the boundary follows what the app
   actually imports, plus only the whitelisted worker modules it reaches
   (`d3_execution_binding`, `d4r1_educational_activation`,
   `windows_protected_staging_digest`).

**Executed evidence.**

| Command | Result |
| --- | --- |
| `check_runtime.py backend` | `RUNTIME_NOT_REQUIRED_PRESENT=sklearn`, `RUNTIME_CLOSURE=COMPLETE`, **exit 0** |
| `check_runtime.py ocr` | reports `sklearn`, `scipy`, `cryptography`, `COMPLETE`, **exit 0** |
| `check_runtime.py worker` | `COMPLETE`, **exit 0** |
| `attest_import_boundary(repo, "backend")` | `[]` |
| `attest_import_boundary(repo, "ocr")` | `[]` |
| `attest_import_boundary(repo, "worker")` | `[]` |

**Non-vacuity.** The attestation was falsified by injecting `import sklearn` and
`from numpy import array` into `backend/app/leak.py`:

- backend → `['sklearn:backend/app/leak.py', 'numpy:backend/app/leak.py']`
- ocr → `['sklearn:backend/app/leak.py']`
- worker → `[]`

Role-specific, and it detects what it claims to detect.

---

## 2. Executable runtime copies: read/execute, no mutation

**Symptom.** The protected runtime had no access at all — the role could not execute the
interpreter Phase C told it to launch.

**Diagnosis.** Phase A granted ACLs on `runtime\<role>`, the **writable** directory, while
Phase C launched `runtimes\<role>`, the **interpreter tree**. They are different objects,
and the second had no ACEs.

**Correction.** The two trees stay separate — a role that can write its interpreter can
change what it executes, which is the whole reason the interpreter is copied. The
executable copies now receive:

- `PROTECTED_EXECUTABLE` for the owning role,
- `NO_ACCESS` for the other three,
- a `runtime_copy_missing` / `runtime_copy_python_missing` blocker when absent.

`deployment_contract.py` gained `runtime_copies` rows (per-role expansion, 16 rows,
84 evaluated cells) and `verify_role_layout.py` evaluates them **against the actual
destination**, not merely directory existence.

---

## 3. Phase C scope

**Symptom.** Phase C printed the newly resolved protected paths, and then executed the
historical ones.

**Root cause, exact.** PowerShell creates a **function-local** variable on assignment. The
five assignments inside `Assert-ExecutionReadiness` therefore never reached the launch
code: the `param()` script-scope bindings kept their **historical** values while the
function printed the protected ones. The evidence looked right — which is why this
survived review.

**Correction.**

- All five are `$script:`-scoped: `RepoRoot`, `BackendPython`, `OcrPython`,
  `WorkerPython`, `DatabaseUrl`.
- `$script:RoleTempDirs` is taken from the authoritative readiness record, with explicit
  refusals (`readiness_record_has_no_role_temp_dirs`, `role_temp_dir_not_recorded`,
  `role_temp_dir_missing`) and **no fallback**. The previous `run\<role>-temp` was a path
  Phase A never created, never permissioned and never verified.
- The dashboard's temp comes from the layout.
- `READINESS_PATH_KEYS` gained `role_temp_dirs` and `runtime_root`.

**Cross-phase key check.** Phase B reads 19 distinct `$PhaseA.*` keys;
`A does not write: []`. Phase C reads `role_temp_dirs` from readiness; present in Phase B's
35-key record.

---

## 4. Revision verification under the restricted role

**Two Windows requirements, neither solved by loosening a global setting.**

*Ownership.* Git refuses a repository whose owner differs from the caller. This deployment
creates that situation deliberately: the protected copy is made by the owner and executed
by a restricted account. A machine-wide `safe.directory=*` would disable the check for
every repository on the machine, including ones this deployment never inspected.

*Locking.* `git status` may refresh the index. The protected copy is not writable by the
role, so Git can fail on a write it never needed.

**Correction.** Every revision read in the three verifying phases now goes through
`Invoke-ScopedGit`, which passes `-c safe.directory=<this repository>` — **scoped to the
path, per invocation** — with `GIT_OPTIONAL_LOCKS=0` and `GIT_TERMINAL_PROMPT=0` set for
the child and restored afterwards. Both Python readers do the same via
`restricted_git_environment()` and a `-c` argument. **No global wildcard exists anywhere.**

**Executed evidence.** Against a fully read-only checkout (all files `0444`, `.git` `0555`):

```
HEAD  = 514208a432866ff4bf361a7601f9553adc8a59f3
tree  = 469c5dece4fe9bbd6af46e9b260459aa57568f1b
dirty = ''            # status --porcelain succeeds read-only
```

---

## Verification

**New executable controls:** `tests/backend/c3/test_urc_r4_r2c_native_preparation_controls.py`
— 16 falsifiers, labelled `executed` / `parsed` / `stubbed` honestly.

**Falsification against the pre-correction code:** 10 of the 16 fail, covering item 1
(presence refusal, evaluate), item 2 (contract rows, verifier expansion), item 3
(`$script:` scope, role temps, readiness keys), item 4 (scoped trust, both readers).

| Suite | Result |
| --- | --- |
| `tests/backend/c3` + `tests/term1_dashboard` | **1173 passed**, 13 skipped |
| `tests/backend` | **2217 passed**, 27 skipped |
| `scripts/verify_term1_integrated.py` | **10/10 areas passed** |
| PowerShell parse (all 7 scripts) | OK |
| `ruff check` (changed files) | clean |
| `ruff format --check` (changed files) | clean |

The 12 `test_urc_operational_commands.py` failures seen mid-work were the operational
CLI's own `working_tree_not_clean` gate refusing an uncommitted tree — verified by
re-running at the committed state, where all 29 pass.

**Honest limits.** No PowerShell ran here; parse-only. No kernel `AccessCheck` executed —
the ACE evaluator is supplemental. `WINDOWS_NATIVE_ACCEPTANCE=OWNER_LOCAL_REQUIRED`,
`GENUINE_ORIGINAL_MODEL_IN_ARENA=NOT_RUN`, `CLINICAL_USE=NOT_AUTHORIZED`, `MERGE=HOLD`.

---

## The owner's Phase A command

For checkout `E:\CardioAssist-URC-514208a` at
`514208a432866ff4bf361a7601f9553adc8a59f3` / tree `469c5dece4fe9bbd6af46e9b260459aa57568f1b`.
Run in an **elevated** PowerShell — Phase A creates directories and applies ACEs. It
authorizes nothing.

```
$C = "E:\CardioAssist-URC-514208a\delivery\term1-dashboard\windows\phase-a-prepare.ps1"

& $C `
    -RepoRoot                "E:\CardioAssist-URC-514208a" `
    -WorkRoot                "E:\CAI-URC-Final-01" `
    -PreparedDatabase        "E:\CAI-URC-Final-01\urc.sqlite3" `
    -ExpectedDatabaseSha256  "355893F60960092DDCAA50388597E7714CE56A822A972608C1F690E280988C9C" `
    -ApprovedCommit          "514208a432866ff4bf361a7601f9553adc8a59f3" `
    -ApprovedTree            "469c5dece4fe9bbd6af46e9b260459aa57568f1b" `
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
    --ops-root "E:\CAI-URC-Final-01" --repo-root "E:\CardioAssist-URC-514208a"
COMMAND_CONTRACT=PASS supplied=17 mandatory=12
```

`-HmacKeyFile` and `-PreparedStageApplied` are supplied because the key exists at the
documented location and the stage is applied. Both are **recorded, not trusted**: Phase A
reads the key with the worker's own refused access still asserted, and `PreparedStageApplied`
only sets the expected-state comparison. **`-DashboardAccount` is deliberately omitted** —
the dashboard role is not provisioned, and naming an account that does not exist would
fail at lookup rather than at the decision.

**Expected outcome:** `PREPARATION_VERDICT=PASS` with
`EXECUTION_READINESS=NOT_ISSUED`, and a populated `runtime_copies` sub-table showing
`PROTECTED_EXECUTABLE` for each owning role. Then **stop**: Phase B is nine separate
decisions, each with a phrase the owner types, and none may be skipped.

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
