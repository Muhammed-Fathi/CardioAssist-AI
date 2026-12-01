# Term 1 A1.3 — Disabled AI/backend integration: synthetic-only implementation delta

- **Status:** `A1_3=IN_PROGRESS` — A1.3 delta delivered for independent review; **no acceptance is claimed**. Operational backend and worker remain disabled. Nothing below activates inference, persists anything, displays anything patient-visible, or falls back to a mock provider.
- **Date:** 2026-12-01 (UTC) · **Branch:** `arena/86a17d3f-cardioassist-ai` · **Stage:** A1.3 of the Candidate-A checkpoint
- **Governance unchanged:** `A1_2_NATIVE_SYNTHETIC=ACCEPTED` · `CONTEMPORARY_ADMISSION=DESIGN_COMMISSIONED` · `HISTORICAL_ADMISSION=CLOSED` · `HISTORICAL_MARKER_PROVENANCE=UNRESOLVED` · `A1=INCOMPLETE` · `A2=NOT_RUN` · `A3=NOT_AUTHORIZED` · `B=NOT_AUTHORIZED` · `C3=READINESS_ONLY`

---

## 1. What A1.3 is — and is not

A1.3 is the **disabled** integration of the reviewed AI-worker building blocks with the reviewed
backend contract layer, exercised end-to-end in an **isolated, fabricated-artifact harness** and
nothing else. It is not an activation, not persistence, not publication, not A2/A3/B, not an
authorization, and not a merge.

## 2. The delta (all additions; nothing replaced; nothing wired to production)

| File | Kind | Purpose |
|---|---|---|
| `term1_ai_worker/synthetic_ipc_harness.py` | new module (test/review-side harness) | Wires, in order: the disabled-worker wire schema (`backend.app.term1_c2.worker.validate_request`) → the actual synthetic predictor through `term1_ai_worker.scientific_wire.project_scientific` (→ `term1_ai_worker.lime_wire.project_lime`) → the PROPOSED response validator (`backend.app.term1_c2.proposed_response.validate_synthetic_response`). Invents digests/UUIDs; rebuilds the stored mapping independently; never authenticates any real bundle |
| `tests/experiments/test_term1_a1_3_synthetic_ipc.py` | new test suite (58 tests) | End-to-end fabricated pending-review document; independent `result_sha256` reconstruction; numerical + 32-coalition SHAP verification on the projected document; LIME CERTIFIED and WITHHELD parity through the registered policy; strict failure shapes; request-schema closed-world refusal; live loopback refusal controls; static guarantees that the operational backend remains inert |

No production module is imported by the harness anywhere on a request path; `backend/app/main.py`
does not import `backend.app.term1_c2.worker`; the worker has no success path (single
`real_ai_not_authorized` site); `term1_ai_worker/synthetic_ipc_harness.py` imports no network,
subprocess, sqlite, pickle, socket or backend module at any level (AST-scanned by test).

## 3. Requirement-by-requirement coverage (CE directive items 1–10)

| # | A1.3 requirement | Where verified |
|---|---|---|
| 1 | Exact request/response schema validation | `validate_request` closed key-set/UUID/hex/binding rules exercised by parametrized refusal tests + duplicate-key refusal; response strict key-set/`module=` `_keys` enforced by the proposed validator on every round-trip |
| 2 | Assessment/attempt/snapshot/generation/fence/worker/panel/source binding | `BINDING_FIELDS` echoed verbatim into the response and rebuilt into `result_sha256`; tamper tests per field refused; replay-with-`generation+1` refused; panel/source identity re-asserted from the request |
| 3 | Exact authenticated artifact and calibration identity | PROPOSED `IDENTITY` literals (D-047 0.2.0 / `CAI-D047-CLEVELAND-EXPLORATORY-V1` / manifest `089f931b…` / source `a74b7efa…`) enforced identically on every accepted document; calibration literals supplied **only** from the caller's trusted binding (intercept 0.2 / slope 1.2 / `exact_raw_log_odds` / `FULL_DEVELOPMENT_OOF_FINAL` / prevalence 0.5 in the synthetic fixture); any drift refused |
| 4 | Independent result-hash reconstruction | `test_result_hash_independently_reconstructed` rebuilds the stored mapping from the wire rules inline (no harness reuse) and asserts equality with the document's `result_sha256`; in addition `harness.reconstructed_result_digest` re-derives it inside the pipeline; tampered digest refused |
| 5 | Actual synthetic predictor through the reviewed wire | `run_synthetic_ipc` calls `predictor.predict_research_only` once with the actual registered `LimeQualityPolicy()`, projects with `project_scientific`, and the validator re-checks every projected literal (signatures, calibrators, fold dispersion, SHAP target vs `calibrated_log_odds`, limitations verbatim) |
| 6 | Independent numerical and SHAP verification | `verify_numerics(coalitions_evaluated == 32, TOLERANCE 1e-7, raw + calibrated log-odds)` asserted on the executed fixtures; projected `shap.target` asserted within 1e-9 of `calibrated_log_odds` |
| 7 | Complete LIME policy parity and nullable/withheld behavior | CERTIFIED path asserted; WITHHELD path produced via `dataclasses.replace` unstable-stability projection (registered `LimeQualityPolicy` only — an off-registry policy changes the policy sha and is refused by `lime_wire`, which is itself pinned by test); certified evidence with unmet fidelity raises; zero-weight withheld payload verified through the validator |
| 8 | Strict failure-response shapes | `INFERENCE_UNAVAILABLE`/`INFERENCE_ABSTAINED`/`INFERENCE_ERROR` with the exact closed reason codes accepted; unknown reason, extra key, and abstention-without-missing-input refused; `PENDING_REVIEW` accepted only with `reason_code=None` and complete scientific payload |
| 9 | Authentication, timeout, framing, malformed-message and replay refusal | Live loopback: wrong token ⇒ 401 `authentication_required`; wrong path ⇒ 404 `not_found`; oversized `Content-Length` ⇒ 413 `payload_too_large`; valid call ⇒ 503 `real_ai_not_authorized` (twice, idempotent replay refusal); `DisabledWorkerClient` refuses anything but 503; malformed/oversize/duplicate-key requests refused before any inference seam |
| 10 | No production dispatch, persistence, patient-visible score, or mock fallback | Static guarantees: worker `.py` carries no `PENDING_REVIEW`; `main.py` does not reference the worker; harness AST-clean of dispatch/persistence surfaces; no test writes to any database; `MOCK_SYNTHETIC` provider and research inference scope unchanged; operational backend/worker remain disabled |

## 4. Rerun commands (Linux 3.11.2 sandbox; no 3.12.9 claim)

    python3 -m pytest tests/experiments/test_term1_a1_3_synthetic_ipc.py -q        # 58 passed
    python3 -m pytest tests/experiments/test_term1_conditional_historical.py -q    # 77 passed, 5 skipped
    python3 -m pytest tests/experiments/test_term1_native_candidate_runtime.py -q # 5 skipped by design (Linux)
    python3 -m pytest tests/backend/term1_c2 tests/backend/c2/test_a1_disabled_api.py \
      tests/backend/c2/test_c2_r1_idempotency_recovery.py \
      tests/backend/c2/test_c2_r3_portability_isolation.py \
      tests/backend/c2/test_c2_r4_worker_boundaries.py \
      tests/backend/c2/test_c2_worker_ipc.py \
      tests/backend/c2_core/test_a1_dormant_preflight.py -q                      # 117 passed, 3 skipped

All tests are synthetic-only; no historical artifact, key, database or network target is contacted.

## 5. Not done in A1.3 (deliberately)

No production dispatch wiring; no `inference_result` or result CAS access; no persistence; no
publication; no patient-visible surface; no migration of any kind (Scenario M′ direction only — no
revision reserved, no ORM change, no raw SQL); SAFE_SCOPE result-insertion barrier preserved; no
unratified contract amendment silently ratified (any amendment, if desired, goes back to CE as a
decision request); legacy `MOCK_SYNTHETIC` provider untouched; research inference scope untouched.
