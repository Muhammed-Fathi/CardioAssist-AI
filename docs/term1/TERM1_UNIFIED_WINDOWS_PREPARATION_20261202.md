# Term 1 — Unified Synchronization and Integration Closure (§7 Windows preparation)

- **Directive:** Central Engineering, 2026-12-02 — *Final Unified Synchronization and Integration Closure*.
- **Disposition carried:** `INTEGRATION_IMPLEMENTATION=COMPLETE_CANDIDATE`,
  `TRIGGER_INVENTORY_CORRECTION=ACCEPTED_IN_PRINCIPLE`, `C3_LINEAR_MIGRATION=RECEIVED`,
  `FINAL_SOURCE_SYNCHRONIZATION=REQUIRED`, `WINDOWS_VERIFICATION=HOLD`.
- **Branch:** `arena/4cda2423-cardioassist-ai` (base `delivery/term1-prototype` @ `070aff26`).
- **Owner execution:** **NOT REQUESTED.** `WINDOWS_VERIFICATION=HOLD` stands until Central
  Engineering lifts it. Nothing in this document asks an owner to run anything yet.
- **Gate statuses unchanged:** `A2=NOT_RUN`, `A3=NOT_AUTHORIZED`, `B=NOT_AUTHORIZED`,
  historical admission `CLOSED`, C4 **not** accepted.

---

## 1. What Windows will have to prove (and what Linux already did *not* prove)

Linux/POSIX evidence in this branch is one evidence class. It never substitutes for native
Windows evidence, and the Windows procedure does **not** re-assert Linux counts. In particular:

| Property | Linux evidence (this branch) | Windows evidence needed |
|---|---|---|
| Migration atomicity (DDL + stamp) | injected failures, disposable DBs | same, native `sqlite3` build |
| 42-trigger inventory / barrier | fresh upgrade, negative probes | same, native file locking |
| Completion ownership order | real triggers, real app | same (no change expected) |
| Protected loading seam | 22 tests | 22 tests, plus native two-account NTFS staging is a **separate**, already-accepted class (`A1_1_NATIVE_SYNTHETIC_STAGING=ACCEPTED`, HEAD `cfc4a0b`) |
| Skip counts | 19 skipped in `tests/backend` | **may differ — never asserted** |

Windows path semantics (case-insensitive names, `MAX_PATH`, file locking, `CTRL_BREAK`) are the
reason the suites are re-run rather than inferred.

## 2. Preconditions (owner machine)

1. Windows 10/11 x64, PowerShell 5.1+ (`$PSVersionTable.PSVersion.Major -ge 5`).
2. `py -3.12` available (the launcher). Python 3.11 is also acceptable to
   `term1_ai_worker.verify_local_bundle`; the script pins 3.12 because that is the reviewed
   Windows interpreter.
3. Git with the repository cloned, and the published branch fetched:
   `git fetch origin arena/4cda2423-cardioassist-ai`.
4. A dedicated, disposable local account is **not** required for this procedure (it uses
   synthetic fixtures only and no second account). The A1.1-R2 two-account staging procedure
   remains a separate, already-accepted runbook
   (`docs/term1/TERM1_A1_1_R2_WINDOWS_PROTECTED_STAGING_RUNBOOK.md`) and is **not** repeated here.
5. No real keys, no owner database, no historical bundles, no clinical data, no network
   services. Every database the run touches is created under pytest's temporary directory
   inside a fresh run folder.

## 3. One consolidated procedure

```powershell
# 1) Get exactly the reviewed commit (fill in the identities from the §8 return).
cd <repo>
git fetch origin arena/4cda2423-cardioassist-ai
git checkout --detach origin/arena/4cda2423-cardioassist-ai
git rev-parse HEAD          # must equal ExpectedSha
git rev-parse 'HEAD^{tree}' # must equal ExpectedTree
git status --porcelain -uno # must print nothing

# 2) Run the whole procedure as ONE command. It refuses any other commit/tree.
powershell -ExecutionPolicy Bypass -File scripts/verify_term1_unified_windows.ps1 `
    -ExpectedSha  <40-hex HEAD from §8> `
    -ExpectedTree <40-hex tree from §8>

# 3) Record the printed evidence folder (LOCALAPPDATA\TERM1UNIFIED-<12 hex>).
#    Copy it (do not move, do not delete) into the owner evidence store and hash it:
Get-ChildItem -Recurse <folder> | Get-FileHash -Algorithm SHA256 |
    Sort-Object Path | Format-Table -AutoSize | Out-File <folder>\SHA256SUMS.txt
```

The script is fail-closed and order-bound:

1. **identity** — `HEAD`, tree, branch, clean tracked tree, published tip == HEAD;
2. **interpreter** — fresh disposable venv, `pip check`, exact A1 runtime pins asserted
   (`numpy 1.26.4`, `scipy 1.15.3`, `scikit-learn 1.6.1`, `joblib 1.4.2`,
   `threadpoolctl 3.6.0`) because `verify_local_bundle` refuses anything else;
3. **sources** — `scripts/verify_sources.py` (byte-identical contract sources);
4. **suites** — one JUnit XML per selection: `tests/backend/c3`, A1 completion
   (`test_term1_actual_application_integration.py`), A1 protected loading
   (`test_term1_protected_loading_seam.py`), A1 admission
   (`test_term1_admission_checkpoint.py`), A1.5 (`test_term1_a1_5_integration_candidate.py`),
   and the whole `tests/backend`;
5. **integrated** — `scripts/verify_term1_integrated.py --json <folder>\integrated.json`
   must report **10/10** areas;
6. **gates** — `git diff --check`, clean tracked tree at the end; ruff output is retained as
   *advisory* only (ruff is not part of the pinned requirement set).

**Never** in this procedure: deleting the worktree, `git clean`, `git reset --hard`, dropping
databases, re-running a migration in place, or "repairing" a database. On any failure the run
stops, the worktree and every output file stay exactly as they were, and the failure is reported
to Central Engineering. A failed run is never retried by mutating the environment.

## 4. What each result means

| Observation | Interpretation |
|---|---|
| All suites + 10/10 areas pass, clean tree | native Windows corroboration of the unified candidate at that exact commit/tree |
| A skip count differs from Linux | expected; must be **reported per selection**, never reconciled by editing tests |
| `runtime_pin_mismatch` | the venv does not carry the reviewed pins — re-create only the disposable venv, report the actual versions |
| `revision mismatch` / `missing required tables` at startup | the fail-closed startup guard fired; the database was not produced by this revision graph — **do not** stamp or repair it |
| A migration failure-window test fails | the atomicity guarantee is not met on that platform: stop, retain the disposable DB file, report |
| Anything requiring a real key, real bundle, real database | **out of scope, CLOSED** — do not do it |

## 5. Evidence to retain (owner)

- the whole `LOCALAPPDATA\TERM1UNIFIED-*` folder (JUnit XML per selection, `integrated.json`,
  `ruff-advisory.txt`, `SHA256SUMS.txt`);
- `python --version`, `pip --version`, `pip list` (or `pip freeze`) inside that venv;
- `git rev-parse HEAD` / `git rev-parse 'HEAD^{tree}'` output;
- the per-selection `tests=/failures=/errors=/skipped=` lines printed by the script.

## 6. Out of scope for this preparation

- No owner-database migration, no production database, no backup/restore exercise.
- No A2 execution (`A2=NOT_RUN`), no A3/B activation (`NOT_AUTHORIZED`), no C4 acceptance.
- No historical artifact access and no real deserialization (admission `CLOSED`).
- No claim that Windows results exist yet: `WINDOWS_VERIFICATION=HOLD`.
