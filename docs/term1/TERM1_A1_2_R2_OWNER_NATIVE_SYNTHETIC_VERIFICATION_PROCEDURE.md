# Term 1 A1.2-R3 — Final owner-native synthetic verification procedure (for the reviewed candidate; not executed here)

- **Status:** `PREPARED_FOR_OWNER_EXECUTION` — Arena has not run this procedure, cannot run it (it requires the isolated Windows workstation), and nothing below authorizes it to run. A previous native attempt (A1.2-R3) FAILED at fixture setup and is preserved in `TERM1_A1_2_R3_NATIVE_EXECUTION_FIXTURE_FAILURE.md`; this procedure documents the corrected A1.2-R4 candidate.
- **Date:** 2026-12-01 (UTC) · **Branch:** `arena/86a17d3f-cardioassist-ai` · **Stage:** A1.2-R4 of the Candidate-A checkpoint
- **Scope:** synthetic fixtures only. **No historical bundle, no historical marker, no historical deserialization, no key material other than test-only keys, no database connection, no network.**

This is the ONE final owner-native synthetic verification procedure for the A1.2-R3 candidate. It complements — and does not repeat — the accepted A1.1-R2 native procedure; it adds the A1.2-R3 native candidate-runtime acceptance selection.

---

## Preconditions (all mandatory; stop on any failure)

1. Candidate identity: on the owner's workstation, `git fetch`; record `git rev-parse HEAD 'HEAD^{tree}'`. Expected HEAD: the exact commit the A1.2-R4 publication message records; expected tree: its tree. `git status --porcelain --untracked-files=all` must be empty; ancestry check against the A1.2-R3 publication base `a7aefa072a702944b47e0341ece02dccfe65766d` (and the A1.2-R2 base `eae2fc973e2df715ae2790d3b5a758a6816a249b`) must succeed.
2. Isolated environment: reuse — never recreate — `C:\Program Files\CardioAssist-A1-Python3129\python.exe` and the disposable worker venv per `TERM1_A1_1_R2_WINDOWS_PROTECTED_STAGING_RUNBOOK.md`; the environment must be the Python **3.12.9** candidate, not any other interpreter.
3. `python -V` recorded verbatim; `python -c "import numpy, scipy, sklearn, joblib, threadpoolctl; print(numpy.__version__, scipy.__version__, sklearn.__version__, joblib.__version__, threadpoolctl.__version__)"` recorded verbatim and compared to the candidate pins (Python 3.12.9 · numpy 1.26.4 · scipy 1.15.3 · scikit-learn 1.6.1 · joblib 1.4.2 · threadpoolctl 3.6.0). Any deviation ⇒ **STOP**; record as blocked; no override.
4. `pip check` in the protected worker environment ⇒ "No broken requirements found." Any other output ⇒ STOP.
5. Linux-sandbox evidence (Python 3.11.2, MOCKED-RUNTIME E2E tests) is a **separate evidence class** and is accepted only as corroboration; it never substitutes for this procedure, and the Linux 3.11.2 interpreter is NOT permitted to impersonate the candidate runtime.

## Step 1 — Native candidate-runtime acceptance selection (mandatory; zero monkeypatching)

    python -m pytest tests/experiments/test_term1_native_candidate_runtime.py -q

- This module invokes the REAL `candidate_runtime()` inside the actual synthetic loading pipeline for both the empirical and producer routes, plus exact-fixture-inventory/numerics and structural gate-ordering checks. It contains **no monkeypatching and no runtime substitution**.
- **Expected on the candidate runtime: `5 passed, 0 skipped`.**
- **If any test SKIPS, or collection shows anything other than 5 passed: the environment is not the candidate runtime — STOP; record as blocked; do not impersonate, do not monkeypatch, do not proceed.**
- Every test in this module skips (never passes) off-candidate; a skip here is a hard stop for native acceptance, not a soft signal.

## Step 2 — Portable module (corroboration only; NOT native evidence)

    python -m pytest tests/experiments/test_term1_conditional_historical.py -q

- **Expected on the candidate runtime: `77 passed, 0 skipped`.** This module includes the platform-independent fixture-registration regression `test_native_candidate_module_fixture_closure` (A1.2-R4), which verifies the native module's complete transitive fixture closure without running the native pipeline and is valid on any platform. Every test in this module that monkeypatches `candidate_runtime()` is MOCKED-RUNTIME portable coverage (explicitly labelled as such in its docstrings); its pass here corroborates pipeline logic only and is **not** native-runtime evidence. (On Linux 3.11.2 the same selection is `77 passed, 5 skipped` — the native module is skipped there by design; fixture resolution is verified independently by the closure regression.)

## Step 3 — Combined invocation (if both are run together)

    python -m pytest tests/experiments/test_term1_native_candidate_runtime.py tests/experiments/test_term1_conditional_historical.py -q

- **Expected on the candidate runtime: `82 passed, 0 skipped`** (5 native + 77 portable).
- Any failure, error, warning-as-error tripwire propagating from the real synthetic seam load, or unexpected skip ⇒ STOP; record as NOT_RUN/blocked; do not patch around it.

## Step 4 — Record, verbatim and separately

(i) measured interpreter and pins from precondition 3; (ii) test counts and durations per step; (iii) the fact that the exact-candidate-runtime check was exercised **for real** (no monkeypatching) in Step 1; (iv) machine/session identity (hostname, workdir path) and timestamp; (v) the explicit non-actions: no historical bundle access; no `historical_loading_not_ratified` bypass; `verify_local_bundle.py` unmodified; no keys created; no database access; `A2=NOT_RUN`; `A3=NOT_AUTHORIZED`; `C3=READINESS_ONLY`; historical marker `UNRESOLVED`; no clinical claim.

## Step 5 — Reviewer spot-check (not the executor)

One synthetic E2E case is spot-checked end-to-end: captured bytes → authenticated HMAC → real measured runtime → seam load → 32-coalition numerics within TOLERANCE 1e-7 → LIME policy withholding → missingness abstentions — agreeing that the only deserialization consumed the captured immutable bytes and the pipeline refused nothing because of substitution (there is none).

## Step 6 — Publication of the outcome records exactly

Candidate HEAD/tree, measured runtime, per-step counts and durations, skip reasons (expected: none in Steps 1–2), deviations (expected: none), and the explicit non-actions in Step 4. Any deviation from this procedure ⇒ outcome is `NOT_RUN` or `BLOCKED` with the observed code, never "passed with notes".

## Failure handling

Any failure, ambiguity, or unexpected warning-as-error identity ⇒ immediate STOP; preserve logs verbatim; record as blocked with evidence; return to Central Engineering. No retries past the first genuine failure without fresh review; no dependency substitution; no pin relaxation; no warning-filter relaxation; no skip admission.

## What this procedure is not

It is not A2, not an admission, not a native-custody attestation for any real artifact, not a clinical-validity statement, not authorization for A3/B, and not a substitute for independent review of the candidate. A pass means only: the reviewed synthetic candidate behaves as designed on the native candidate runtime.
