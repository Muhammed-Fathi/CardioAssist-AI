# Term 1 A1.2-R3 — Owner-native execution record: fixture setup failure (preserved)

- **Status:** `PRESERVED_FAILURE_EVIDENCE` — this record documents a real owner-native execution outcome. It is not a pass, not custody evidence, and not an admission.
- **Date:** 2026-12-01 (UTC) · **Branch:** `arena/86a17d3f-cardioassist-ai` · **Stage:** A1.2 (R3 correction review) of the Candidate-A checkpoint

---

## 1. Verified owner-native environment

- Windows 11, build 22621.
- Python 3.12.9 · NumPy 1.26.4 · SciPy 1.15.3 · Scikit-learn 1.6.1 · Joblib 1.4.2 · Threadpoolctl 3.6.0.
- `REAL_CANDIDATE_RUNTIME=PASS` · `pip check PASS`.
- Candidate verified before execution: HEAD `a7aefa072a702944b47e0341ece02dccfe65766d` · tree `e9cedba69e779707ae73e95bc659d36a66b6a597` · worktree clean.

## 2. What was executed and the result

Command (native acceptance selection):

    python -m pytest tests/experiments/test_term1_native_candidate_runtime.py -q

Result: **2 passed, 3 setup errors, 0 skipped, exit 1, 6.11 s.**

- Passing: `test_native_candidate_runtime_matches_pins`, `test_native_runtime_gate_precedes_deserialization` (no fixture parameters).
- Setup errors: the three native synthetic E2E tests (`test_native_synthetic_e2e_empirical_route`, `test_native_synthetic_e2e_producer_route`, `test_native_synthetic_fixtures_exact_inventory_and_numerics`).

The wrapper correctly **stopped**. The portable and preservation suites that would follow in the owner-native procedure were **NOT_RUN**. No workaround was attempted.

## 3. Confirmed root cause (Central Engineering, independently inspected published source)

`tests/experiments/test_term1_native_candidate_runtime.py` imported `synth_identity` but omitted its transitive fixture dependency `synth_manifest`. The portable module declares:

    @pytest.fixture(scope='module')
    def synth_identity(synth_package, synth_captured, synth_manifest):

The three native E2E tests therefore failed during fixture setup with:

    fixture 'synth_manifest' not found

**This is a test-fixture registration defect. It is NOT an established model, numerical, dependency, runtime or custody failure.** No conclusion about the candidate pipeline, the numerical oracle, LIME withholding, repeatability, missingness, the synthetic byte loader, the authorization binding, or the custody boundary may be drawn from this result in either direction.

## 4. Disposition

- Correction issued as A1.2-R4: import `synth_manifest`; add a platform-independent fixture-registration regression (`test_native_candidate_module_fixture_closure`) that cannot be hidden by the native module's off-candidate skip; verify the complete transitive fixture closure and resolution for the three native E2E tests; preserve the five native tests, real candidate-runtime verification and all numerical/refusal assertions; no monkeypatching in the native selection.
- Linux fixture-resolution evidence is explicitly separate from native execution. Native A1.2 execution must be re-run (procedure: `TERM1_A1_2_R2_OWNER_NATIVE_SYNTHETIC_VERIFICATION_PROCEDURE.md`) against the R4 candidate before A1.2 can advance.
- Prior native failure evidence (this document) is preserved verbatim; no failure is overwritten by the R4 correction.

## 5. Non-actions

No historical artifact access; no historical deserialization; no key material; no migration; no activation; no merge; no claim of native A1.2 pass. Historical issuance and historical loading remain unconditionally closed; the contemporary-admission owner decision remains pending; `HISTORICAL_MARKER_PROVENANCE=UNRESOLVED`; `HISTORICAL_ADMISSION=CLOSED`.
