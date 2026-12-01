# Term 1 A1.3 — Disabled AI/backend integration: synthetic-only implementation delta

- **Status:** `A1_3=IN_PROGRESS` — A1.3-R1 correction cycle delivered for independent review; **no acceptance is claimed**. Operational backend and worker remain disabled. Nothing below activates inference, persists anything, displays anything patient-visible, or falls back to a mock provider.
- **Date:** 2026-12-01 (UTC) · **Branch:** `arena/86a17d3f-cardioassist-ai` · **Stage:** A1.3 (A1.3-R1 correction) of the Candidate-A checkpoint
- **Governance unchanged:** `A1_2_NATIVE_SYNTHETIC=ACCEPTED` · `CONTEMPORARY_ADMISSION=DESIGN_COMMISSIONED` · `HISTORICAL_ADMISSION=CLOSED` · `HISTORICAL_MARKER_PROVENANCE=UNRESOLVED` · `A1=INCOMPLETE` · `A2=NOT_RUN` · `A3=NOT_AUTHORIZED` · `B=NOT_AUTHORIZED` · `C3=READINESS_ONLY`

---

## 1. What A1.3 is — and is not

A1.3 is the **disabled** integration of the reviewed AI-worker building blocks with the reviewed backend contract layer, exercised end-to-end in an **isolated, fabricated-artifact harness** and — since A1.3-R1 — across a **real process and transport boundary**. It is not an activation, not persistence, not publication, not A2/A3/B, not an authorization, and not a merge. Historical artifact admission remains `CLOSED`; historical evidence issuance remains unconditionally closed.

## 2. The delta (all additions; nothing replaced; nothing wired to production)

| File | Kind | Purpose |
|---|---|---|
| `backend/app/term1_c2/proposed_response.py` | additive refactor only | `_validate()` extracted; new public `validate_synthetic_response_against_expected_identity()` — identical validation semantics with a caller-supplied strict-shaped expected-identity boundary (`_expected_identity_shape`; `serving_eligibility` pinned RESEARCH_ONLY, `clinical_use_authorized` pinned False, digests 64-hex, bundle-name pattern). The operational validator `validate_synthetic_response` is behavior-identical to before (passes the pinned D-047 `IDENTITY` to the same code path); its 36 existing tests pass unchanged. **The operational historical identity validator was not relaxed, altered, or bypassed.** |
| `term1_ai_worker/synthetic_ipc_harness.py` | new module (test/review-side) | In-process wiring (unit/component scope), the actual-artifact boundary builders (A1.2 fixture discipline: a genuinely trained synthetic D-047-profile package, optionally accepted-variant twin), the synthetic development-inventory authenticator, the bounded 127.0.0.1 client `synthetic_post` (framing/caps/deadline), the test-only `CompletionLedger`, and the shared `executor_handle()` pipeline used by the isolated worker |
| `term1_ai_worker/synthetic_ipc_worker.py` | new module (**TEST-ONLY**, spawned) | Isolated synthetic worker: loopback-only, authenticates env/argv token, validates the request with the reviewed `validate_request`, authenticates the **development inventory** (manifest pin + HMAC + files-table + synthetic-only eligibility), loads only via the reviewed verified-byte loader, predicts on the actual synthetic model, abstains **before** inference when optional fields are missing, projects with the reviewed scientific wire, replies with the proposed-contract document, flushes, then drains and exits 0. Never a success path for the operational worker; never referenced by `backend/app/*` |
| `tests/experiments/test_term1_a1_3_authenticated_ipc.py` | new (16 tests) | A1.3-F01/F02 — actual authenticated synthetic artifact binding; substitution controls with correctly recomputed hashes |
| `tests/experiments/test_term1_a1_3_isolated_ipc.py` | new (20 tests) | A1.3-F03/F04 — real process+transport round trip; abstention across the boundary; framing/auth/caps/truncation/deadline/termination controls; replay/completion guard; operational inertness |
| `tests/experiments/test_term1_a1_3_synthetic_ipc.py` | retained, labels corrected | In-process component tests; evidence classification added (observed vs forced negative controls); static inertness guard made explicit (AST is not transitive isolation) |

Module dependency rule: nothing under `backend/app/main.py`, `backend/app/term1_c2/worker.py` or `worker_client.py` references `synthetic_ipc_worker` or `synthetic_ipc_harness` (pinned by test). The harness **does** import reviewed `backend.app.term1_c2` contract modules by design — isolation is established by test-only entrypoints and by no operational path importing the harness, **not** by import-root AST checks, which are a coarse guard and are labelled as such wherever used.

## 3. Requirement-by-requirement coverage (CE directive items 1–10, A1.3-R1)

| # | A1.3 requirement | Where verified |
|---|---|---|
| 1 | Exact request/response schema validation | `validate_request` closed-world refusal (parametrized) + duplicate-key refusal; proposed validator closed key-sets; new boundary validator reuses identical code path |
| 2 | Full assessment/attempt/snapshot/generation/fence/worker/panel/source binding | `BINDING_FIELDS` echoed, rebuilt, re-digested; per-field tamper refusal; `completion_fence_mismatch`/`duplicate_completion` (test-only ledger); echo-mismatch vs cross-attempt replay distinguished at both validator and ledger layers |
| 3 | Exact authenticated artifact and calibration identity | D-047 literals retained **only** as a contract-shape boundary for review tests. The actual-artifact boundary derives `manifest_sha256` from the authenticated capture, siblings from the capture bytes, and calibration literals **independently from the authenticated `calibration.json` bytes**; `bundle_dir_name`, `source_sha256` (documented synthetic placeholder) and model identity come from the capture. D-047 relabelling with recomputed hashes is refused (control). **No fabricated artifact is labelled the real D-047 bundle.** |
| 4 | Independent result-hash reconstruction | Reconstructed twice independently (inline wire-rule rebuild in tests; `harness.reconstructed_result_digest`); both equal the document's `result_sha256` on the actual artifact and across the process boundary |
| 5 | Actual synthetic predictor through the reviewed scientific wire | The isolated worker loads via `from_verified_synthetic_bytes` (real verified-byte loading of the actual package), predicts with the actual L2 LR synthetic model, projects with `project_scientific`; the test-side backend validates independently |
| 6 | Independent numerical and SHAP verification | `verify_numerics` on the actual artifact: `coalitions_evaluated == 32`, `additivity_passed is True`; projected `shap.target == calibrated_log_odds` (±1e-9) |
| 7 | Complete LIME policy parity and nullable/withheld behavior | CERTIFIED naturally observed on the fixture (asserted as observed); WITHHELD enforced by the registered policy under a deliberately-forced unstable stability report — **labelled a withholding-enforcement negative control, not a quality measurement**; off-registry policies refused by `lime_wire` (pinned) |
| 8 | Strict failure-response shapes | `INFERENCE_UNAVAILABLE/ABSTAINED/ERROR` closed reason codes; abstention from isolated worker across the boundary; extra key/unknown reason/abstention-without-missing refused; unexpected-failure inside the worker becomes `INFERENCE_ERROR/worker_error`, never a score |
| 9 | Authentication, timeout, framing, malformed-message and replay refusal | Isolated boundary: 401/404/413/400 (malformed JSON, Content-Length fraud, truncated body); client-side response cap (600 KB fake server), deadline expiry (2 s sleeper vs 0.5 s deadline), response truncation, mid-request worker termination (SIGKILL), exact-replay (ledger), cross-attempt/generation/fence replay (validator + ledger) |
| 10 | No production dispatch, persistence, patient-visible score, or mock fallback | Static guarantees: operational worker has no success path and no `PENDING_REVIEW`; `main.py` never imports the worker; `test_only_modules` referenced nowhere under `backend/app`; no DB access anywhere on the exercised paths; `MOCK_SYNTHETIC` provider and research inference scope unchanged |

## 4. What is deliberately NOT here

No production dispatch; no result CAS write; no `inference_result` access; no persistence or publication; no patient-visible surface; no migration of any kind (Scenario M′ direction only — no revision reserved, no DDL); SAFE_SCOPE result-insertion barrier preserved; `tr_result_insert_forbidden` byte-exact (re-verified on a disposable migrated revision-08 database by `tests/backend/c2/test_a1_4_revision08_invariants.py`); legacy `MOCK_SYNTHETIC` unchanged; research inference scope unchanged; operational backend/worker remain disabled.

**Completion/replay eligibility is test-only.** `CompletionLedger` (in-memory, process-local) demonstrates exact duplicate-completion refusal and fence-mismatch refusal. Live completion eligibility requires the production CAS — fence consumption, generation compare-and-swap, snapshot/consent/assignment reauthorization and atomic exactly-once completion in one `BEGIN IMMEDIATE` under the SAFE_SCOPE barrier — that is **A1.4 scope**, documented, not implemented here.

## 4a. Verification deltas reconciled this turn (exact counts)

A1.3-F01/F02: 16 passed · A1.3-F03/F04: 20 passed · A1.3 in-process suite: 58 passed · conditional_historical: 77 passed · lime_wire_policy + independent_checks + verified_byte_loader: 38 passed · combined backend transport/activation/preflight selection incl. the new revision-08 invariants: 121 passed, 3 skipped, 30 subtests. All counts measured on Linux Python 3.11.2 (venv pins: ruff/pytest/cryptography + requirements-dev; scikit-learn 1.6.1 / numpy 1.26.4 / scipy 1.15.3 / joblib 1.4.2).

## 5. Rerun commands and observed results (Linux 3.11.2; separate evidence class)

    python3 -m pytest tests/experiments/test_term1_a1_3_authenticated_ipc.py -q   # 16 passed
    python3 -m pytest tests/experiments/test_term1_a1_3_isolated_ipc.py -q       # 20 passed
    python3 -m pytest tests/experiments/test_term1_a1_3_synthetic_ipc.py -q      # 58 passed
    python3 -m pytest tests/experiments/test_term1_conditional_historical.py -q  # 77 passed
    python3 -m pytest tests/experiments/test_term1_lime_wire_policy.py tests/experiments/test_term1_independent_checks.py tests/experiments/test_term1_verified_byte_loader.py -q
    python3 -m pytest tests/backend/term1_c2 tests/backend/c2/test_a1_disabled_api.py tests/backend/c2/test_c2_r1_idempotency_recovery.py tests/backend/c2/test_c2_r3_portability_isolation.py tests/backend/c2/test_c2_r4_worker_boundaries.py tests/backend/c2/test_c2_worker_ipc.py tests/backend/c2/test_a1_4_revision08_invariants.py tests/backend/c2/test_a1_synthetic_activation_sql.py tests/backend/c2_core/test_a1_dormant_preflight.py -q   # 121 passed, 3 skipped, 30 subtests

Evidence classes (reported separately):

- **In-process component tests** (F01/F02 handshake, projections, refusals): 58 + 16 tests.
- **Actual synthetic artifact loading**: the isolated and authenticated suites load the actual trained synthetic package through `from_verified_synthetic_bytes`; no historical artifact is ever opened.
- **Actual isolated IPC execution** (process + transport boundary): 20 tests, incl. loopback round-trip, abstention across the boundary, fail-closed error shape, and clean one-shot shutdown with exit 0.
- **Negative controls**: substitution (model/calibration/response identity/lineage) with recomputed hashes; tampered capture; D-047 relabelling; replay/duplicate/fence; framing/auth/caps/truncation/deadline/termination — all refused.
- **Native Windows evidence**: NONE for A1.3 (the native 3.12.9 gate covers A1.1/A1.2 only and is preserved; no claim of 3.12.9 execution of A1.3 code is made here; the Linux 3.11.2 venv is the measured interpreter).
- **Linux-only evidence**: everything in §5.
