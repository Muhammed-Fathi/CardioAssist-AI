# Term 1 A1.3 — owner-native acceptance selection (procedure; NOT executed; NOT a claim of native evidence)

- **Status:** prepared procedure only. The A1.3 native selection has **not** been run on the owner's machine. Nothing in this document is evidence of any kind until the owner runs it on the accepted native boundary and records the outcome.
- **Date prepared:** 2026-12-01 · **Branch:** `arena/86a17d3f-cardioassist-ai`
- **Governance:** native acceptance remains the owner's act; evidence classes stay separate; Linux 3.11.2 results reported for this cycle are **not** native Windows / Python 3.12.9 evidence; A1.1/A1.2 native acceptances are unaffected and are not re-verified.

## Binding preconditions

1. The exact candidate commit and tree (as published for this cycle) is checked out cleanly on the owner's native Windows machine, on the same boundary used for the A1.2-R4 acceptance (`C:\Program Files\CardioAssist-A1-Python3129\python.exe` or the equivalent accepted native 3.12.9 installation).
2. The `.venv-ai-worker` interpreter is the actual full ML pins (Python 3.12.9; numpy 1.26.4; scipy 1.15.3; scikit-learn 1.6.1; joblib 1.4.2; threadpoolctl 3.6.0); `pip check` clean; `pip freeze` recorded verbatim in the acceptance record.
3. `USERPROFILE` is the owner profile; no `PYTHONPATH`, no `PIP_*` overrides, no monkeypatching of runtime verification anywhere in the selection (the suite contains none and the acceptance record must state so).
4. No historical artifact is accessed; the exercised artifacts are the fabricated, trained, synthetic D-047-profile package built inside the test fixtures. The operational backend/worker remain disabled.

## Focused selection (exact commands; run from the repository root)

```powershell
& "C:\Program Files\CardioAssist-A1-Python3129\python.exe" -m pytest `
  tests/experiments/test_term1_a1_3_authenticated_ipc.py `
  tests/experiments/test_term1_a1_3_isolated_ipc.py `
  tests/experiments/test_term1_a1_3_synthetic_ipc.py `
  tests/backend/term1_c2/test_proposed_response.py `
  -q
```

Expected outcome class (not a substitute for running it): all selected tests pass with zero failures and zero skips other than the platform-tagged native cases, if any are introduced later.

## What this selection proves (and does not)

- Proves, owner-natively: the actual trained synthetic package can be spawned into, loaded by, validated across and numerically compared on the real Python 3.12.9 scientific stack; the test-only isolated IPC boundary behaves as on Linux; framing/auth/caps/truncation/deadline/termination controls hold on Windows (termination assertion is platform-aware: `proc.returncode == -SIGKILL` is POSIX-only, asserted only there).
- Does **not** prove, and must not be represented as proving, anything about the historical artifact, historical producer versions, historical reproducibility, A2/A3/B, operational inference, or any activation path.
- The accepted A1.1/A1.2 native evidence records remain the only native acceptance evidence for their respective scopes; this selection adds, at most, one more bounded native evidence class for A1.3 after the owner executes and records it.

## Reporting requirements for a native run

Record: exact HEAD/tree; machine/user/profile; `python -V`, interpreter identity, `pip freeze`, `pip check` output; command line; full pytest output summary (including counts); confirmation that `USERPROFILE` semantics were honored; whether any environment override existed (there must be none); the result class per test (PASS/FAIL); and the explicit statement that this is bounded synthetic component/integration evidence only.
