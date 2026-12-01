# Term 1 A1.2-R2 — Final owner-native synthetic verification procedure (for the reviewed candidate; not executed here)

- **Status:** `PREPARED_FOR_OWNER_EXECUTION` — Arena has not run this procedure, cannot run it (it requires the isolated Windows workstation), and nothing below authorizes it to run.
- **Date:** 2026-12-01 (UTC) · **Branch:** `arena/86a17d3f-cardioassist-ai` · **Stage:** A1.2-R2 of the Candidate-A checkpoint
- **Scope:** synthetic fixtures only. **No historical bundle, no historical marker, no historical deserialization, no key material other than test-only keys, no database connection, no network.**

This is the ONE final owner-native synthetic verification procedure for the A1.2-R2 candidate. It complements — and does not repeat — the accepted A1.1-R2 native procedure; it adds the A1.2-R2 synthetic suite candidate evidence.

---

## Preconditions (all mandatory; stop on any failure)

1. Candidate identity: on the owner's workstation, `git fetch`; record `git rev-parse HEAD 'HEAD^{tree}'`. Expected HEAD: the exact commit the A1.2-R2 publication message records; expected tree: its tree. `git status --porcelain --untracked-files=all` must be empty; ancestry check against the A1.2-R1 publication base `9e408b5c03b2e0d975eacc432d48f24ad7facadb` must succeed.
2. Isolated environment: reuse — never recreate — `C:\Program Files\CardioAssist-A1-Python3129\python.exe` and the disposable worker venv per `TERM1_A1_1_R2_WINDOWS_PROTECTED_STAGING_RUNBOOK.md`; the environment must be the Python **3.12.9** candidate, not any other interpreter.
3. `python -V` recorded verbatim; `python -c "import numpy, scipy, sklearn, joblib, threadpoolctl; print(numpy.__version__, scipy.__version__, sklearn.__version__, joblib.__version__, threadpoolctl.__version__)"` recorded verbatim and compared to the candidate pins (Python 3.12.9 · numpy 1.26.4 · scipy 1.15.3 · scikit-learn 1.6.1 · joblib 1.4.2 · threadpoolctl 3.6.0). Any deviation ⇒ **STOP**; record as blocked; no override.
4. `pip check` in the protected worker environment ⇒ "No broken requirements found." Any other output ⇒ STOP.
5. Linux-sandbox evidence (Python 3.11.2, monkeypatched candidate-runtime check) is a **separate evidence class** and is accepted only as corroboration; it never substitutes for this procedure. Do not cite Linux numbers as Python 3.12.9 results.

## Steps

1. In the candidate checkout, run the A1.2-R2 module suite:
   `python -m pytest tests/experiments/test_term1_conditional_historical.py -q`
   **Expected on the native 3.12.9 runtime: all tests pass, 0 skipped.** The candidate-runtime check binds for real on this interpreter (no monkeypatching exists on this path). Any failure, error, warning-as-error tripwire propagating from the real synthetic seam load, or non-zero exit ⇒ STOP; record as NOT_RUN/blocked; do not patch around it.
2. Run the directly relevant preservation suites (capture, handoff, admission, custody helpers; not the full A1 suite):
   - `python -m pytest tests/experiments/test_term1_conditional_historical.py tests/experiments/test_term1_captured_bundle.py -q` (add any additional capture/handoff/admission suites the reviewer names),
   **expected: all pass, 0 skipped**, except pre-accepted platform skips (which must match the known skip list exactly; any new skip ⇒ STOP).
3. Record, verbatim and separately: (i) measured interpreter and pins from precondition 3; (ii) test counts and duration; (iii) the fact that the exact-candidate-runtime check was exercised **for real** (not via monkeypatch) on this interpreter; (iv) machine/session identity (hostname, workdir path) and timestamp.
4. Explicitly record what was NOT done and remains closed: no historical bundle access; no `historical_loading_not_ratified` bypass; `verify_local_bundle.py` unmodified; no keys created; no database access; `A2=NOT_RUN`; `A3=NOT_AUTHORIZED`; `C3=READINESS_ONLY`; historical marker `UNRESOLVED`; no clinical claim.
5. A reviewer (not the executor) spot-checks one synthetic E2E case: captured bytes → authenticated HMAC → seam load → 32-coalition numerics within TOLERANCE 1e-7 → LIME policy withholding → missingness abstentions — agreeing that the only deserialization consumed the captured immutable bytes.
6. Publication of the outcome records exactly: candidate HEAD/tree, measured runtime, counts, skip reasons if any, deviations (expected: none), and the explicit non-actions in step 4. Any deviation from this procedure ⇒ outcome is `NOT_RUN` or `BLOCKED` with the observed code, never "passed with notes".

## Failure handling

Any failure, ambiguity, or unexpected warning-as-error identity ⇒ immediate STOP; preserve logs verbatim; record as blocked with evidence; return to Central Engineering. No retries past the first genuine failure without fresh review; no dependency substitution; no pin relaxation; no warning filter relaxation; no skip admission beyond the known list.

## What this procedure is not

It is not A2, not an admission, not a native-custody attestation for any real artifact, not a clinical-validity statement, not authorization for A3/B, and not a substitute for independent review of the candidate. A pass means only: the reviewed synthetic candidate behaves as designed on the native candidate runtime.
