# Term 1 A1.3 — owner-native acceptance selection (procedure; NOT executed; NOT a claim of native evidence)

- **Status:** prepared procedure only. The A1.3 native selection has **not** been run on the owner's machine. Nothing in this document is evidence of any kind until the owner runs it on the accepted native boundary and records the outcome.
- **Date prepared:** 2026-12-01 · **Branch:** `arena/86a17d3f-cardioassist-ai` · **Supersedes:** the interpreter paragraph of the procedure prepared earlier this cycle (A13-R3-03 correction).
- **Governance:** native acceptance remains the owner's act; evidence classes stay separate; Linux 3.11.2 results reported for this cycle are **not** native Windows / Python 3.12.9 evidence; A1.1/A1.2 native acceptances are unaffected and must **not** be re-run without a specific new defect.

## Interpreters — binding identities (corrected)

There are exactly two interpreters in play, and they are interchangeable for nothing:

1. **Custody-worker interpreter (NOT for this selection):**
   `C:\Program Files\CardioAssist-A1-Python3129\python.exe`
   This is the accepted machine-wide embeddable interpreter used for the custody-worker scope. It is **not** the full scientific ML environment and must **not** be used to run the A1.3 test selection.
2. **Owner-native scientific interpreter (the ONLY interpreter for this selection):**
   `E:\CardioAssist-A1-Windows-4d1b7a8\.venv-ai-worker\Scripts\python.exe`
   Python **3.12.9** with the six candidate pins: NumPy **1.26.4**, SciPy **1.15.3**, scikit-learn **1.6.1**, joblib **1.4.2**, threadpoolctl **3.6.0**.

## Binding preconditions

1. The exact candidate commit and tree is checked out cleanly on the owner's native Windows machine (this cycle: the published A1.3-R3 candidate named in the release note), worktree clean (`git status --porcelain=v1 -uall` empty).
2. All measurements come from `E:\CardioAssist-A1-Windows-4d1b7a8\.venv-ai-worker\Scripts\python.exe` — the same interpreter that pytest will use and that the spawned synthetic IPC worker inherits via `sys.executable`. The spawned child is an actual child process of this interpreter; the acceptance record must state the child-process identity (the test harness spawns `sys.executable -u -m term1_ai_worker.synthetic_ipc_worker ...`; the record must confirm the resolved executable path of both parent and child — e.g. from `sys.executable` in the test process and the worker's interpreter path recorded by the operator).
3. Measure and record, verbatim, before running anything:

   ```powershell
   & "E:\CardioAssist-A1-Windows-4d1b7a8\.venv-ai-worker\Scripts\python.exe" -V
   & "E:\CardioAssist-A1-Windows-4d1b7a8\.venv-ai-worker\Scripts\python.exe" -c "import sys, numpy, scipy, sklearn, joblib, threadpoolctl; print(sys.executable); print(numpy.__version__, scipy.__version__, sklearn.__version__, joblib.__version__, threadpoolctl.__version__)"
   & "E:\CardioAssist-A1-Windows-4d1b7a8\.venv-ai-worker\Scripts\python.exe" -m pip check
   & "E:\CardioAssist-A1-Windows-4d1b7a8\.venv-ai-worker\Scripts\python.exe" -m pip freeze
   ```

   Expected: `Python 3.12.9`; versions `1.26.4 1.15.3 1.6.1 1.4.2 3.6.0` (in the printed order); `pip check` reports no broken requirements; `pip freeze` recorded verbatim in the acceptance record. **Any deviation ⇒ STOP; record as blocked; no override, no substitution, no pin relaxation.**
4. `USERPROFILE` is the owner profile; no `PYTHONPATH`, no `PIP_*` overrides, no monkeypatching of runtime verification anywhere in the selection (the suite contains none and the acceptance record must state so).
5. No historical artifact is accessed; the exercised artifacts are the fabricated, trained, synthetic D-047-profile package built inside the test fixtures. The operational backend/worker remain disabled.
6. The Linux 3.11.2 venv used by this cycle's development runs is a **separate evidence class** and is never cited as native Windows evidence.

## Focused selection (exact commands; run from the repository root)

```powershell
cd E:\CardioAssist-A1-Windows-4d1b7a8
& "E:\CardioAssist-A1-Windows-4d1b7a8\.venv-ai-worker\Scripts\python.exe" -m pytest `
  tests/experiments/test_term1_a1_3_authenticated_ipc.py `
  tests/experiments/test_term1_a1_3_isolated_ipc.py `
  tests/experiments/test_term1_a1_3_synthetic_ipc.py `
  tests/backend/term1_c2/test_proposed_response.py `
  -q
```

Expected outcome (counts as measured on Linux 3.11.2 for the identical test files; the native record must report the observed numbers, which must match if the environment is the accepted one):

| File | Tests |
|---|---|
| `tests/experiments/test_term1_a1_3_authenticated_ipc.py` | 18 passed |
| `tests/experiments/test_term1_a1_3_isolated_ipc.py` | 34 passed |
| `tests/experiments/test_term1_a1_3_synthetic_ipc.py` | 58 passed |
| `tests/backend/term1_c2/test_proposed_response.py` | 25 passed |
| **Total** | **135 passed** |

Any failure, ambiguity, or unexpected warning-as-error identity ⇒ immediate **STOP**; preserve logs verbatim; record as blocked with evidence; return to Central Engineering. No retries past the first genuine failure without fresh review; no pin relaxation; no warning-filter relaxation; no skip admission.

## Backend-integrated native tests (combined environment rule, 2026-12-02)

Backend-integrated native tests (any selection that imports the backend package) must use the reviewed combined test environment recorded in `docs/term1/TERM1_A1_3_A1_4_NATIVE_ACCEPTANCE_20261202.md`, and a fresh pytest base strictly within the OS temp directory whenever the existing Windows ACL helper requires it. The ACL helper is never weakened. Documentation-only changes never trigger an A1.1/A1.2/A1.3 native rerun.

## What this selection proves (and does not)

- Proves, owner-natively: the actual trained synthetic package can be spawned into, loaded by, validated across and numerically compared on the real Python 3.12.9 scientific stack; the test-only isolated IPC boundary behaves as on Linux; framing/auth/caps/truncation/deadline/termination controls hold on Windows (termination assertion is platform-aware: `proc.returncode == -SIGKILL` is POSIX-only, asserted only there; on Windows the assertion is non-zero exit, with the process actually terminated).
- Does **not** prove, and must not be represented as proving, anything about the historical artifact, historical producer versions, historical reproducibility, A2/A3/B, operational inference, or any activation path.
- The accepted A1.1/A1.2 native evidence records remain the only native acceptance evidence for their respective scopes; this selection adds, at most, one more bounded native evidence class for A1.3 after the owner executes and records it.

## Reporting requirements for a native run

Record: exact HEAD/tree; machine/user/profile; `python -V`; interpreter path; `sys.executable`; child-process identity for the spawned worker; `pip freeze` and `pip check` verbatim; import/distribution versions of the five ML packages; command line; full pytest output summary (including counts); confirmation that `USERPROFILE` semantics were honored; whether any environment override existed (there must be none); the result class per test (PASS/FAIL); and the explicit statement that this is bounded synthetic component/integration evidence only.
