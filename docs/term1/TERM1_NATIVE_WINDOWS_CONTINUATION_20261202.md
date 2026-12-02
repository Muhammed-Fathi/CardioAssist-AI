# Term 1 — Native Windows Continuation (after Script 15 admission correction)

- **Correction commit:** the published HEAD of `arena/4cda2423-cardioassist-ai` that contains
  this document (see the batch return for the exact `HEAD`/tree pair; the document ships inside
  that commit, so it cannot embed its own hash).
- **Previously owner-verified:** `f197926efe41110df9af410e3ac7d75dda25ddbb` /
  tree `0f2570cd419f47b656171b0503184e49ac3d41c7` (Script 15).
- **Previous native evidence folder (KEEP — do not delete, do not move):**
  `C:\Users\wifi\AppData\Local\TERM1UNIFIED-7f67c872edda`
- **Status:** `WINDOWS_VERIFICATION=HOLD` for the *new* HEAD. Owner execution is requested for the
  bounded continuation only; nothing else changed and no other selection is re-opened.

---

## 1. What this continuation is (and is not)

Script 15 stopped at the admission suite: five tests failed on native Windows because the test
fixture prepared its synthetic private directories with `mkdir(mode=0o700)` and its fake signing key
with `chmod(0o600)` — operations that establish **no** NTFS DACL, so the production refusal in
`term1_ai_worker/verify_local_bundle.py::_read_key` fired first with
`signing_key_permissions_invalid`.

The correction changes **only synthetic fixture preparation**, using the reviewed cross-platform
helpers. The production loader, its ACL verification, its refusal codes and every expected
downstream refusal are unchanged.

This procedure therefore:

* re-runs the **corrected admission suite** (must now be 18 passed, 0 failed);
* runs the selections Script 15 had **not yet executed** — A1.5, the full backend regression and the
  integrated verification report;
* **does not repeat** the three selections Script 15 already verified on native Windows, because the
  correction provably cannot reach them (see §3).

## 2. Prerequisites (unchanged from Script 15)

1. Windows 10/11 x64, PowerShell 5.1+.
2. The **established owner interpreter** (Python 3.12.9) — passed as `-PythonPath`. Nothing is
   created, installed or upgraded; Ruff is **not** installed.
3. Repository with the branch fetched, clean tracked worktree.

## 3. Equivalence basis for not repeating three selections

The correction's diff since `f197926` touches exactly two paths:

| Path | Effect on the owner-verified selections |
|---|---|
| `tests/experiments/test_term1_admission_checkpoint.py` | only the admission selection |
| `scripts/verify_term1_unified_windows.ps1` | orchestration only — never imported by any test |

Proof of non-reachability (all true at this HEAD):

* `tests/backend/c3/**` — byte-identical to `f197926`; no changed file is inside it.
* `tests/experiments/test_term1_actual_application_integration.py` — byte-identical.
* `tests/experiments/test_term1_protected_loading_seam.py` — byte-identical.
* The only production module the changed test exercises through a real path is
  `ai/filesystem_security.py` — **byte-identical** (the helpers were already correct; the fixture was
  not using them).
* No `conftest.py` under `tests/` changed, so collection for the other selections is identical.

The run records this explicitly in `equivalence.json` (carried-forward vs. re-run selections).
If any of the above is not true at the HEAD you check out, the script still runs everything — the
carry-forward is per-selection and requires the prior JUnit XML to exist.

## 4. Procedure (one command)

```powershell
cd <repo>
git fetch origin arena/4cda2423-cardioassist-ai
git checkout --detach origin/arena/4cda2423-cardioassist-ai
git rev-parse HEAD            # must equal ExpectedSha from the return
git rev-parse 'HEAD^{tree}'   # must equal ExpectedTree from the return
git status --porcelain -uno   # must print nothing

powershell -ExecutionPolicy Bypass -File scripts/verify_term1_unified_windows.ps1 `
    -ExpectedSha   <40-hex HEAD from the return> `
    -ExpectedTree  <40-hex tree from the return> `
    -PythonPath    'C:\<established>\Scripts\python.exe' `
    -FromEvidence  'C:\Users\wifi\AppData\Local\TERM1UNIFIED-7f67c872edda'
```

`-FromEvidence` is the continuation staging: for the three owner-verified selections it copies the
prior JUnit XML forward **into the new run folder** (the old folder is only read), records the
inheritance, and writes `equivalence.json`. Everything else — the corrected admission suite, A1.5,
the backend regression and the integrated report — runs fresh.

If you prefer a fully independent run (no carry-forward at all), omit `-FromEvidence`: the same
command then executes all six selections. It is longer, not different in meaning.

## 5. Expected observations (what "correct" looks like)

| Selection | Expected at this HEAD |
|---|---|
| `c3-workflow` (`tests/backend/c3`) | 133 passed, 5 skipped — *carried forward* from Script 15 (byte-identical) |
| `a1-completion` | 42 passed — *carried forward* |
| `a1-loading` | 22 passed — *carried forward* |
| **`a1-admission`** | **18 passed, 0 failed** (was 10 passed / 5 failed; the 5 fixture failures must be gone) |
| `a1-5` | **first native execution** — expected 18 passed (Linux evidence) |
| `backend` | **first native execution** — expected 1576 passed / 19 skipped on Linux; native skip counts may differ and are reported, never asserted |
| integrated | **first native execution** — `10/10 areas passed` |
| ruff advisory | `SKIPPED (advisory: ruff not installed in this environment)` — never a gate |

If a carried-forward selection is *not* byte-identical at your checked-out HEAD, the script cannot
know it (it only sees the files at that HEAD); in that case omit `-FromEvidence` and let it re-run.

## 6. Gates and retention

Every mandatory step is gated on its exit code (`Check-Exit`); the Ruff advisory is explicitly
non-gating and cannot terminate the run even on PowerShell 5.1 native stderr. On any failure the
worktree and every output stay in place — **nothing is cleaned up or deleted**, and the previous
evidence folder is never written to.

Retain the new `LOCALAPPDATA\TERM1UNIFIED-<id>` folder (JUnit XML per selection, `equivalence.json`,
`integrated.json`, `ruff-advisory.txt`, `ruff-advisory.exit.txt`), plus `python --version` and the
per-selection `tests=/failures=/errors=/skipped=` lines printed by the script.

## 7. Still out of scope

A2 `NOT_RUN`; A3 `20261202_11` unauthorized and outside `versions/`; B unauthorized; C4 not
accepted; historical admission `CLOSED`; no real keys, real artifacts, datasets, model changes,
activation, owner-database access or merge.
