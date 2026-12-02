# Term 1 A1.2 — Conditional owner-local historical bundle verification architecture

- **Status:** `A1_2_NATIVE_SYNTHETIC=ACCEPTED` — the A1.2-R4 candidate was executed owner-native (Windows 11 build 22621, Python 3.12.9; native selection 5 passed/0 failed/0 errors/0 skipped, portable+preservation 101 passed/0 skipped/55.58 s, aggregate 106 passed; HEAD `9f25bd73c364f111369841b62f129ff0bd0f06fe`, tree `c869c03b71020b1ad99b0233ee1456cf1d9d08e8`, worktree CLEAN) and accepted by Central Engineering on 2026-12-01. Controlling acceptance record: `TERM1_A1_2_R4_NATIVE_SYNTHETIC_ACCEPTANCE.md`. The superseded field `A1_2=NATIVE_VERIFICATION_BLOCKED_FIXTURE_SETUP` described the pre-acceptance state at A1.2-R4 publication and is preserved by the acceptance record and by `TERM1_A1_2_R3_NATIVE_EXECUTION_FIXTURE_FAILURE.md` (verbatim; never rewritten).
- **Date:** 2026-12-01 (UTC) · A1.2-R4 revision (fixture-registration correction) of the `a7aefa0` R3 publication — acceptance recorded this date
- **Branch:** `arena/86a17d3f-cardioassist-ai` (base HEAD for A1.2 work: `cfc4a0b1c74a8aaf98187e6617879cb2d230dfba`, tree `51322b15c4f9a092246c2425ec83fb8249baaeb8`)
- **Stage:** A1.2 (A1.2-R4 corrections) of the Candidate-A execution checkpoint (A1 authorized; A2/A3/B not)
- **Independent review outcome:** Central Engineering rejected acceptance of the original A1.2 delivery (R1), then issued A1.2-R1's corrections; after reviewing the R1 publication (`9e408b5`), CE issued **A1.2-R2: Focused Evidence Boundary Closure**, confirming the evidence-provenance defect (test-only all-true controls could mint a PASS-shaped historical record) and the envelope-integrity/binding defects, and directing the snapshot, key/authority, marker, migration, verification and publication corrections recorded here. A1.1-R2 native synthetic acceptance remains accepted; A1.2 remains incomplete pending R2 review.
- **A1 overall:** `A1=INCOMPLETE` · **A2:** `NOT_RUN` · **A3:** `NOT_AUTHORIZED` · **B:** `NOT_AUTHORIZED` · **C3:** `READINESS_ONLY`
- **Historical marker provenance:** `UNRESOLVED` (`SYNTHETIC_FIXTURE_ONLY_HISTORICAL_UNRESOLVED`)
- **Historical admission & real deserialization:** `CLOSED` — this document does not open them
- **No historical bundle, signing key or private evidence was accessed for this work.** All artifacts exercised by the new tests are fabricated (simulated accepted bundles, test-only HMAC keys, invented digests, synthetic authorization/evidence records).

---

## 1. What A1.2 is — and is not

A1.2 completes the **conditional architecture** for owner-local verification of the one bounded
historical bundle (`cai_real_cleveland_d047_20261027T070610Z_deffa577`). It wires the existing,
reviewed safe building blocks into a single fail-closed conditional pipeline and adds the missing
strict interfaces for the two proposed evidence routes. It is **not** A2, does **not** admit the
historical bundle, does **not** deserialize it, establishes **no** historical producer versions or
reproducibility, and claims **no** clinical validity. The historical loading path remains
fail-closed in every environment, in the Linux sandbox and on the owner's Windows workstation,
until every prerequisite below is independently reviewed and separately ratified by the owner.

Standing guarantees reaffirmed by this work:

- the production gates in `term1_ai_worker/verify_local_bundle.py`
  (`producer_compatibility_unproven`, `deserialization_custody_unproven`,
  `verified_byte_loader_not_implemented`) are **unmodified** (pinned by test);
- no new model was introduced; no retraining; no alteration of any historical artifact;
- no runtime database writes; no inference publication; no `inference_result` access;
- no pathname-reopen loader was added; the loading boundary remains byte-stable and handle-bound
  in the accepted native custody implementation, reused — not rebuilt;
- warnings (including `InconsistentVersionWarning`) are established as errors **before** any
  deserialization scope is entered;
- unconditional refusals were not removed, stubbed or weakened to make a demonstration succeed.

## 1A. A1.2-R2 correction summary (independent review closure of the evidence boundary)

Central Engineering verified the R1 publication and issued A1.2-R2: *Focused Evidence Boundary Closure*. The R2 corrections, all implemented and synthetic-tested on Linux:

**R2-01 — Evidence provenance (confirmed defect; closed).** Test code could build an all-`True` `ExecutionControls`, wrap it in the reviewable report type and mint a PASS-shaped `term1.a2.empirical-evidence/v1` record; the suite asserted PASS. Fixed by construction, not by obscurity: the report type is now `SyntheticExecutionReport` (provenance **must** be `synthetic_fixture`; historical provenance strings refused as `synthetic_execution_only`), and **`build_empirical_evidence_record` is an unconditional refusal (`historical_evidence_issuance_closed`) — no production-shaped historical A2 PASS issuer exists in this candidate**. The proposed evidence *schema* remains only as a PROPOSED review contract; a clearly-labelled test-only schema fixture exists inside the test module and is never admitted as evidence. Regression controls pin: all-True synthetic controls cannot mint historical evidence; relabeling a constructed object does not establish historical execution; arbitrary caller metadata cannot substitute for execution identity (the report's `source_sha256` is the literal `SYNTHETIC_PACKAGE_SOURCE_UNAUTHENTICATED` for synthetic development packages); genuine synthetic execution remains verifiable; historical issuance remains closed.

**R2-02 — Envelope integrity and binding (confirmed defects; closed).** `build_evidence_envelope` now round-trips the record through the strict `term1.a2.empirical-evidence/v1` parser and signs the parser's output (never the caller's dictionary); the signed payload is exactly the strict contract. `parse_evidence_envelope` now **mandates every expected binding** (authorization id, commit, tree, deployment, expected identity mapping, six sibling digests, review-record digest, and — new — an explicit `expected_reference_status` with consistent digest semantics) via sentinel refusal (`empirical_evidence_conflict`) when any is omitted; `expected_identity=None` is no longer expressible. Reference-expectation semantics are **symmetric**: `AUTHENTICATED_MATCH` requires the record digest to equal the independently expected digest; `NOT_AVAILABLE` requires a null record digest and refuses a supplied expected digest (downgrade attempt); a `NOT_AVAILABLE` expectation cannot dodge an independently expected digest and vice-versa. **Valid HMAC is not proof that any execution occurred; every historical admission API remains closed; nothing in this candidate admits anything.**

**R2-03 — Synthetic input/loading boundary (closed).** The captured mapping is snapshotted **once, before any hashing or parsing** (`snapshot_captured`): non-mapping input refused, planted quarantine sentinel refused first, unknown inventories refused, non-`bytes` values refused, per-file payloads above `MAX_FILE` (64 MiB) refused, aggregate payloads above `MAX_TOTAL` (128 MiB) refused; the returned snapshot is an exact, caller-independent immutable-bytes inventory used by every later stage (authentication, digest comparison, loading, execution reporting, and the source↔stage handoff). Synthetic packages have no source binding at all: the execution report's `source_sha256` is the literal `SYNTHETIC_PACKAGE_SOURCE_UNAUTHENTICATED`, and no caller-supplied source metadata is represented as authenticated historical source evidence. Fixture outcomes are gated on an **exact expected outcome inventory** (`expected_fixture_inventory`: exactly two `VERIFIED` + two `ABSTAINED_OPTIONAL_FIELD_MISSING`, exact key sets, `coalitions_evaluated == 32`, `repeatable is True`, finite non-negative `max_abs_discrepancy` float, non-empty `lime_status`) — never on vacuous `all()` predicates. `from_verified_synthetic_bytes` performs trusted-local **path** verification at call time before deserializing the captured bytes; it is **not** continuous native custody, **not** historical authentication and **not** historical admission, and is documented as exactly that (`ai/inference.py`, `conditional_historical.py`). Strict runtime verification is preserved outside monkeypatched test paths (the monkeypatch pattern exists for Linux 3.11.2 corroboration only; see §4).

**R2-04 — Key/authority boundary (ratified as UNRATIFIED; no keys created).** The proposed HMAC schemas remain UNRATIFIED. Authorization-issuance authority and evidence-issuance authority are separate roles with separate keys and separate domains; **no shared protected key is proposed**, and any future shared-key proposal must carry an explicit written justification of its trust implications for Central Engineering approval (a shared key couples the two failure domains and voids independent signature semantics). A concrete future trusted-local provisioning and custody boundary is REQUIRED before any ratification: offline, operator-witnessed provisioning; distinct keys per role under owner-local protected directories with private ACLs and no copies outside the boundary; documented rotation and emergency revocation; an independently recorded high-water/ledger binding so a restored backup can never resurrect a revoked authorization; review-record binding for every use. No keys were created, no key material accessed, no external signing infrastructure assumed, no owner-local historical access performed or permitted by this work.

**R2-05 — Historical marker.** Provenance discovery not reopened; the marker remains `UNRESOLVED`. One prepared owner decision for a possible *contemporary admission* policy (present-day evidence only; provenance explicitly remains UNRESOLVED; design-phase authorization only if selected) is recorded in `TERM1_A1_2_R2_CONTEMPORARY_ADMISSION_OWNER_DECISION.md`; it is not executed and infers nothing.

**R2-06 — Migration disposition.** Central Engineering has **selected Scenario M′** (accepted revision 08 → dormant activation scaffold → future C3 revision) as the architectural direction, subject to final implementation design review; Scenario N′ is **rejected**. ORM metadata parity for `a3_activation_state` is the **recommended** ownership mode (not a raw-SQL exception); six mandatory design corrections (DISABLED-only CHECK insufficiency; dormant/active/revoked state invariants; revision-08 checkpoint verification vs current-head startup; exact per-state trigger inventories; anti-rollback/high-water recovery — backup restore alone must never resurrect a revoked authorization; populated-upgrade preservation via row digests as well as counts) are recorded in `TERM1_A1_4_MIGRATION_DEPENDENCY_FORECAST.md`. **No migrations authored or executed; no revision number reserved; C3 remains `READINESS_ONLY`.**

**R2-07/08 — Bounded verification.** Focused suite + preservation tests executed first, then the full experiments preservation suite; Linux Python **3.11.2** results are reported separately from the pinned candidate (Python **3.12.9**) and the latter was **NOT** executed; the monkeypatched candidate-runtime check in Linux is recorded as exactly that. One final owner-native synthetic verification procedure for the reviewed candidate is prepared in `TERM1_A1_2_R2_OWNER_NATIVE_SYNTHETIC_VERIFICATION_PROCEDURE.md` (not executed). No historical artifact was accessed.

## 1B. A1.2-R3 correction summary (minimal native readiness)

Central Engineering accepted the R2 historical evidence issuance closure and issued **A1.2-R3: Minimal Native Readiness Correction**. Two bounded corrections, no architecture change:

**R3-01 — Actual candidate runtime verification.** The R2 publication's pipeline E2E tests unconditionally replace `candidate_runtime()` with a lambda, so even on the native 3.12.9 workstation they would not exercise the real measurement. Fixed by adding a dedicated native acceptance selection, `tests/experiments/test_term1_native_candidate_runtime.py` (**5 tests**): it invokes the REAL `candidate_runtime()` inside the actual synthetic loading pipeline for both the empirical and producer routes, asserts measured `platform.python_version()=='3.12.9'` and measured distribution versions equal the candidate pins, enforces the exact fixture inventory and 32-coalition numerics with the registered tolerance, and structurally orders the runtime gate before deserialization. It contains ZERO monkeypatching and skips (never passes) off the exact candidate runtime — Linux 3.11.2 is not permitted to impersonate the candidate. The existing E2E/deserialization tests remain, explicitly labelled **MOCKED RUNTIME (portable)** in their docstrings; a new control `test_incompatible_runtime_refuses_before_deserialization` proves an incompatible runtime (both the raising contract and a returned-but-wrong pins dict) refuses with `runtime_pin_mismatch` **before any deserialization** (seam never invoked). The pipeline additionally refuses a returned-but-wrong measured dict (defense in depth). Expected native commands and exact counts are in the owner-native procedure (`TERM1_A1_2_R2_OWNER_NATIVE_SYNTHETIC_VERIFICATION_PROCEDURE.md`): native selection `5 passed` on candidate; `5 skipped` elsewhere; combined selection `81 passed` on candidate.

**R3-02 — Fail closed on invalid synthetic fixture outcomes.** Previously the pipeline computed `inventory_ok` for controls but `verdict()` unconditionally returned `SYNTHETIC_CONDITIONAL_PIPELINE_VERIFIED`. Fixed in two layers: the orchestrator now REFUSES with `fixture_inventory_mismatch` when the exact outcome inventory (two VERIFIED + two abstained; exact key sets; 32 coalitions; finite non-negative discrepancy; non-empty lime_status) is not satisfied — no successful report exists on malformed numerical results — and `SyntheticExecutionReport.verdict()` refuses with `synthetic_verification_failed` (naming the failed controls) unless every REQUIRED execution control (authentication, quarantine absence, byte-exact load, warnings-strict, fixtures, numerics, LIME, repeatability, missingness) is exactly true. The intentionally false out-of-scope controls (acceptance marker, native custody, refusal battery) never block the verdict and remain reported as false. Orchestrator-level regression: malformed/incomplete numerical payloads refuse before any report; verdict-level regression pins per-control refusal and out-of-scope non-blocking semantics. Registered numerical tolerance and LIME verdict semantics are unchanged.

## 1C. A1.2-R4 correction summary (minimal fixture-registration correction)

The A1.2-R3 candidate (`a7aefa0`) was executed owner-natively (Windows 11 build 22621; Python 3.12.9; NumPy 1.26.4; SciPy 1.15.3; Scikit-learn 1.6.1; Joblib 1.4.2; Threadpoolctl 3.6.0; REAL_CANDIDATE_RUNTIME=PASS; pip check PASS). Result: **2 passed, 3 setup errors, 0 skipped, exit 1, 6.11 s** — the wrapper stopped; subsequent portable and preservation suites were NOT_RUN. Preserved verbatim in `TERM1_A1_2_R3_NATIVE_EXECUTION_FIXTURE_FAILURE.md`. Root cause (Central Engineering, confirmed against the published source): the native module imported `synth_identity` but omitted its transitive dependency `synth_manifest` → `fixture 'synth_manifest' not found` on the three native E2E tests. A test-fixture registration defect — NOT a model, numerical, dependency, runtime or custody failure.

R4 correction (tests-only; no production, dependency, pin, custody or architecture changes): `synth_manifest` imported in `tests/experiments/test_term1_native_candidate_runtime.py`; new platform-independent regression `test_native_candidate_module_fixture_closure` (portable module) verifies the native module's **complete transitive fixture closure** without running the native pipeline and independently of the off-candidate skip — it FAILS on the R3 source and PASSES on the R4 source (verified). Native module's five tests, real candidate-runtime verification and every numerical/refusal assertion are preserved unchanged; the native selection still contains zero monkeypatching. Full transitive closure (all module-scoped): `synth_package`, `synth_captured`, `synth_manifest`, `synth_identity`, `synth_siblings`, `synth_context` (+ pytest builtins). Native execution must be re-run against the R4 candidate before A1.2 can advance; Linux fixture-resolution evidence is separate from native execution.

## 2. Implementation — modules added (all synthetic-tested, none connected to admission)

| Module | Role |
|---|---|
| `term1_ai_worker/strict_json.py` | Shared strict primitives: bounded UTF-8 JSON object decoding with duplicate-key and nonfinite rejection; canonical serialization for HMAC domains; exact closed-key/type/format validators (RFC 3339 UTC `Z`, UUIDv4, 64-hex, 40-hex, bundle-name, printable-ASCII bounds, path-like string rejection). |
| `term1_ai_worker/producer_compatibility.py` | PROPOSED strict parser for `term1.producer-compatibility/v1` (the producer-evidence amendment route). Bounded (≤65,536 B), closed top-level keys, duplicate-free, no nulls/nonfinite, exact six `producer_versions`, identity binding against caller-supplied literals, `hmac-sha256-local-compatibility-record-v1` attestation over domain `b'cardioassist.term1.producer-compatibility/v1\x00'` (single NUL byte, 0x00, terminator as committed) + canonical JSON; key ID is the full lowercase SHA-256 of the key (as the proposal text states). Enforces the exact candidate pins (`producer_version_mismatch`). |
| `term1_ai_worker/empirical_authorization.py` | PROPOSED strict interfaces for the empirical route: (a) `term1.a2.empirical-authorization/v1` — the machine-checkable binding record implied by the ratification draft's grant wording (exact 40-hex reviewed commit/tree, UUIDv4 IDs, owner/reviewer IDs, RFC 3339 UTC validity window, the ten artifact identity literals, exact six sibling digests, exact candidate pins, `evidence_schema_version` pin, attestation `hmac-sha256-local-empirical-authorization-v1` over domain `b'cardioassist.term1.a2.empirical-authorization/v1\x00'` single-NUL terminator, key ID = SHA-256[:16] mirroring the bundle-producer convention). **R1 (A12-F05):** binds to independently established expected `deployment_id`/`owner_id`/`reviewer_id` boundary arguments (caller-supplied key + caller record is never authorization; the expected boundary must come from the trusted local boundary, never from the record). (b) `term1.a2.empirical-evidence/v1` — the closed sanitized evidence record as proposed in the ratification draft (twelve control booleans exactly `true`, `reference_status` enum with conditional digest presence, fixed `UNPROVEN`/`NOT_ASSESSED`/`NONE` historical literals, `verdict`=`PASS`). **R2-01: `build_empirical_evidence_record` is an UNCONDITIONAL refusal (`historical_evidence_issuance_closed`) — no production-shaped historical A2 issuer exists in this candidate; the schema remains a PROPOSED review contract only.** Proposed signed **evidence envelope** (`term1.a2.empirical-evidence-envelope/v1`, domain `b'cardioassist.term1.a2.empirical-evidence/v1\x00'` single-NUL terminator, scheme `hmac-sha256-local-a2-evidence-envelope-v1`, key ID = SHA-256[:16]) — **R2-02: `build_evidence_envelope` round-trips the record through the strict parser and signs the parser's output only; `parse_evidence_envelope` mandates every expected binding (authorization id, commit/tree, deployment, expected identity mapping (no `None` permitted), six sibling digests, review-record digest and an explicit `expected_reference_status` with symmetric digest semantics) and refuses omissions with `empirical_evidence_conflict`; a valid HMAC is never proof that any execution occurred; every historical admission API remains CLOSED.** No paths, keys, rows or raw outputs can enter; canonical output contains no backslash, drive letter or `..`. |
| `term1_ai_worker/conditional_historical.py` | The conditional orchestrator. Ordered fail-closed stages — provenance/route validation → **R2-03: captured mapping snapshotted ONCE before any hashing/parsing (`snapshot_captured`: non-mapping refused, quarantine sentinel precedes inventory checks, unknown inventories refused, non-`bytes` refused, per-file `MAX_FILE` and aggregate `MAX_TOTAL` caps; every later stage reads the immutable snapshot, never the caller's mapping)** → profile derived from the authenticated byte set (never from the caller's provenance string) → byte-only capture verification (wraps `verify_captured_bytes` on the snapshot; synthetic development packages: pin + manifest HMAC + sibling size/digest + bounded duplicate-free sibling JSON) → optional byte-stable source↔stage handoff (staged mapping snapshotted identically) → **complete authenticated manifest model/protocol/profile/panel identity verified BEFORE any loader** (`manifest_identity_mismatch`) → evidence route (producer: not-ratified refusal; empirical: missing-authorization refusal / parse + deployment/owner/reviewer boundary + **six ACTUAL captured digests bound to the authenticated authorization** (`sibling_digest_mismatch`)) → exact runtime pins → **historical artifacts refuse with `historical_loading_not_ratified` before any deserialization** → authenticated synthetic-only eligibility before any synthetic load (manifest `eligibility.synthetic_only is True` AND `research_authorization is None` AND unaccepted development package; a caller-supplied provenance string is never sufficient) → the ONLY deserialization path consumes the exact captured snapshot through the reviewed seam `ResearchCadPredictor.from_verified_synthetic_bytes` (`io.BytesIO`, never a reopened path, caller loader REMOVED; seam performs trusted-local **path** verification at call time — NOT continuous custody, NOT historical authentication, NOT historical admission) under a warnings-as-errors scope → fixed fixtures (numerics, 32-coalition SHAP, LIME withholding, repeatability, missingness) gated on an **exact expected outcome inventory** (`expected_fixture_inventory`: exactly two `VERIFIED` + two abstentions, exact key sets, `coalitions_evaluated == 32`, `repeatable is True`, finite non-negative discrepancy, non-empty `lime_status`) → **R2-01: returns a `SyntheticExecutionReport` (provenance `synthetic_fixture` only; synthetic development packages carry `source_sha256='SYNTHETIC_PACKAGE_SOURCE_UNAUTHENTICATED'`); historical A2 evidence issuance is unconditionally closed.** |
| `tests/experiments/test_term1_conditional_historical.py` | **67** synthetic-only tests (A1.2-R2): every stage, refusal code, binding failure, fixed HMAC test vectors, genuine fabricated-bundle end-to-end deserialization from authenticated bytes, six-digest parametrized mismatch controls, parametrized manifest-identity mismatch controls, eligibility controls, envelope round-trip/tamper/boundary controls with **symmetric reference-expectation semantics** (missing expected identity, reference downgrade/updodge, mismatched authorization, malformed records), **R2-01 regression controls** (issuance unconditionally closed — even for genuine synthetic executions; all-True synthetic controls cannot mint historical evidence; relabeling a constructed object refused `synthetic_execution_only`; caller metadata cannot substitute for execution identity), **R2-03 controls** (snapshot rejects non-bytes/oversize/aggregate/unknown/planted sentinel; caller-independent copy; exact fixture-inventory semantics accept the genuine fixture and reject vacuous or plausible-but-wrong inventories; synthetic source marked `SYNTHETIC_PACKAGE_SOURCE_UNAUTHENTICATED`; staged mapping snapshotted and bytes-rejected), warnings-scope-through-real-load regression, no-side-effects import scan. No test labels itself custody evidence. |

Reused, not rebuilt (accepted native custody): `windows_bundle_capture.py` (handle-pinned capture),
`windows_protected_staging.py` (two-account NTFS protected staging, Job-Object containment,
integrated synthetic bundle workflow), `windows_custody.py`, `windows_stage_security.py`,
`windows_stage_worker_probe.py`, `captured_bundle.py`, `staged_integrity.py`,
`synthetic_verification.py`, `independent_checks.py` (32-coalition LinearSHAP oracle,
raw + calibrated log-odds numerics, TOLERANCE 1e-7), `empirical_compatibility.py` (CANDIDATE pins:
Python 3.12.9 · numpy 1.26.4 · scipy 1.15.3 · scikit-learn 1.6.1 · joblib 1.4.2 · threadpoolctl 3.6.0).

## 3. Requirement-by-requirement traceability

| Required A1.2 element | Where it lives | State |
|---|---|---|
| Exact historical bundle identity and source binding | `identity_mapping` + capture verification; **R1: the complete authenticated manifest model/protocol/profile/panel identity is verified BEFORE any loader** (`manifest_identity_mismatch`); execution-checkpoint literals remain the reference values | IMPLEMENTED (synthetic-tested) |
| Original producer HMAC authentication | `captured_bundle.verify_captured_bytes` (`hmac-sha256-local-producer-v1`), re-used | IMPLEMENTED (synthetic-tested) |
| Exact six-sibling inventory, digest and size verification | `captured_bundle.verify_captured_bytes` (`manifest.files` table, size_bytes exact, 64-hex SHA-256); INVENTORY = manifest + marker + six siblings, no extras permitted | IMPLEMENTED (synthetic-tested) |
| Acceptance-marker provenance and quarantine checks | Marker parse + binding (`accepted_for_loading is True`, `bundle_acceptance/v1`, dir-name + source-SHA binding) reused; explicit `require_quarantine_free` fast path with exact refusal code `quarantine_sentinel_present`; marker digest pin only from independently reviewed evidence via `expected_marker_sha256`; historical marker provenance remains `UNRESOLVED` (recorded in the acceptance doc) | IMPLEMENTED (synthetic-tested); historical provenance UNRESOLVED |
| Continuous protected custody and authenticated byte-stable handoff through the actual loading boundary | Custody: reuse of the accepted A1.1-R2 native two-account implementation (unmodified). Handoff: `verify_stage_handoff` (source↔stage exact-byte comparison + marker pin; never reopens a path). The actual deserialization boundary remains byte-stable and closed: historical artifacts stop at `historical_loading_not_ratified`; no pathname-reopen loader exists or was added | IMPLEMENTED (synthetic-tested); historical boundary CLOSED |
| Strict verification of the proposed empirical authorization and evidence schemas | `empirical_authorization.parse_empirical_authorization_record` (`term1.a2.empirical-authorization/v1`, PROPOSED; **R1: independently established expected deployment/owner/reviewer boundary binding**) and `parse_empirical_evidence_record` / `build_empirical_evidence_record` / `build_evidence_envelope` / `parse_evidence_envelope` (`term1.a2.empirical-evidence/v1` + PROPOSED envelope); **R1: the six ACTUAL captured sibling digests are bound to the authenticated authorization and to the execution-derived evidence record** | IMPLEMENTED (synthetic-tested); NOT RATIFIED |
| Exact runtime pins | `exact_runtime_pins` (exact six-key equality; no inference, no fallback); candidate pins unchanged | IMPLEMENTED (synthetic-tested) |
| Warning rejection established before deserialization | `warnings_strict_scope` (all warnings → errors incl. `InconsistentVersionWarning`) entered before any loader invocation; proven by test that a warning-emitting `joblib.load` inside the REAL seam propagates with identity out of the pipeline | IMPLEMENTED (synthetic-tested) |
| Independent raw/calibrated numerical checks and 32-coalition LinearSHAP oracle | `independent_checks.verify_numerics` via `synthetic_verification.verify_fixed_synthetic_fixtures` (coalitions_evaluated == 32, max_abs_discrepancy, raw + calibrated log-odds) | IMPLEMENTED (reused, covered by suite) |
| Registered LIME quality policy and withholding behavior | `synthetic_verification` (LimeQualityPolicy via `ai.lime_quality`, `lime_weights_trusted` gate; withholding proven when quality not met); `lime_wire.project_lime` for the proposed certified projection | IMPLEMENTED (reused, covered by suite) |
| Repeatability and missingness/refusal verification | `verify_fixed_synthetic_fixtures` (double prediction, explanation repeatability, `ABSTAINED_OPTIONAL_FIELD_MISSING` for optional missing `trestbps`/`restecg`); refusal controls exercised per parser/capture/pins/quarantine/identity/handoff | IMPLEMENTED (reused + new) |
| Sanitized, bounded evidence output | PROPOSED closed `term1.a2.empirical-evidence/v1` record; **historical issuance is UNCONDITIONALLY CLOSED in this candidate (`historical_evidence_issuance_closed`)**; cannot carry paths, keys, rows or raw outputs; ≤16,384 B; six-sibling digests only; fixed historical literals. A proposed signed evidence envelope binds commit/tree, deployment, authorization identity, six sibling digests, review-record digest and an explicit reference-expectation; **a valid HMAC is never proof that an execution occurred and is not admission** | SCHEMA PROPOSED ONLY; ISSUER CLOSED; envelope PROPOSED |
| Executor-input snapshot boundary (R2-03) | `snapshot_captured` — bounded immutable-byte inventory established BEFORE any hashing/parsing (non-bytes refused; `MAX_FILE`/`MAX_TOTAL` caps; quarantine fast path; unknown inventories refused); the same snapshot feeds authentication, digest comparison, loading, reporting and handoff | IMPLEMENTED (synthetic-tested) |
| Fixture-outcome inventory (R2-03) | `expected_fixture_inventory` — exact outcome multiset enforced before pipeline controls read as passed | IMPLEMENTED (synthetic-tested) |
| Zero runtime database writes or inference publication | New modules import no backend module, `sqlite3`, network, subprocess or pickle roots at ANY level; module-level import roots additionally forbid `ai` (lazy function-level `ai` imports permitted solely to reuse the reviewed synthetic seam, A12-F02); no `inference_result` access; outputs are aggregate verdicts only | IMPLEMENTED (AST-scanned). NOTE (A1.3-R1 correction): AST import-root scans are a coarse static guard; they do NOT establish transitive process or filesystem isolation. Isolation is established by test-only entrypoints plus no operational path importing these modules |

## 4. Test evidence (Linux sandbox; Python 3.11.2 venv `/tmp/venv-ai-worker`, pins present)

- A1.2-R2 focused suite: **67 passed, 0 failed, 0 skipped** (`tests/experiments/test_term1_conditional_historical.py`) — superseded by R3 counts below
- A1.2-R3: `tests/experiments/test_term1_conditional_historical.py` **76 passed, 0 failed**; `tests/experiments/test_term1_native_candidate_runtime.py` **5 skipped (Linux 3.11.2, by design)**
- A1.2-R4: `tests/experiments/test_term1_conditional_historical.py` **77 passed, 0 failed** (incl. `test_native_candidate_module_fixture_closure`); `tests/experiments/test_term1_native_candidate_runtime.py` **5 skipped (Linux 3.11.2, by design)** — on the native candidate runtime both modules together must report **82 passed, 0 skipped**; the Linux run records no Python 3.12.9 evidence and no fixture-setup result for the native selection (resolution is verified by the closure regression instead). A1.2-R3 native execution outcome preserved (2 passed / 3 setup errors); NOT overwritten by R4.
- Full `tests/experiments` preservation suite after the change: **1418 passed, 15 skipped, 0 failed**, 503.78 s (skips are the pre-accepted platform/conditional skips; the Linux run re-measured at the R2 commit)
- `pip check`: **No broken requirements found** (re-verified at R2 commit)
- Linux-sandbox results are a separate evidence class from native Windows results; this document makes no native-Windows claim for A1.2 code and **no claim of Python 3.12.9 execution**: the Linux Python is **3.11.2**, so the exact-candidate-runtime check is exercised via the established monkeypatch pattern and is recorded as exactly that; the native Windows candidate (Python 3.12.9) has NOT executed the A1.2 modules. One final owner-native synthetic verification procedure is prepared (`TERM1_A1_2_R2_OWNER_NATIVE_SYNTHETIC_VERIFICATION_PROCEDURE.md`); it has NOT been executed.
- Native Windows for the A1.2 modules: **NOT_RUN**. The A1.1-R2 acceptance covers only the A1.1-R2 gate (see `TERM1_A1_1_R2_NATIVE_SYNTHETIC_ACCEPTANCE.md`).
- **Genuinely exercised by A1.2-R1 tests:** authenticated manifest HMAC; six captured digests bound to the authenticated authorization; manifest model/protocol/profile/panel identity verified before load; quarantine fast path; warnings-strict scope covering the real seam deserialization; actual byte-stream load from captured bytes (spy-verified `io.BytesIO` carrying the exact captured model bytes); raw/calibrated numerics; 32-coalition LinearSHAP; LIME withholding; repeatability; missingness abstention.
- **NOT established by these tests (do not over-read):** native Windows behavior; historical producer compatibility/reproducibility; historical marker provenance; any A2 verdict; any authorization to load anything real; custody of a real artifact.

## 5. What remains closed / unverified (do not read this document as authorization)

1. **Historical loading path** — `historical_loading_not_ratified` fires after every upstream
   check passes, in every environment. Opening it requires: ratification of one evidence route,
   independent review of the exact A1.2/A2 candidate tree, the native byte-stable custody/handoff
   for the real bundle (A1.1-R2 acceptance covers only synthetic fixtures), and a separate A2
   owner authorization.
2. **Historical producer versions** — `UNPROVEN` under both routes. The empirical route proves
   compatibility of the exact artifact with the exact tested runtime only; it never asserts
   historical provenance, and it does not assert clinical validity, A3, B or activation.
3. **Historical marker provenance** — `UNRESOLVED`; the marker is unsigned and requires
   independently established custody-chain evidence; a caller-supplied digest pin is not one.
4. **`term1.producer-compatibility/v1`** — proposal, not ratified; HMAC domain, key-ID shape
   (full SHA-256 per proposal text) and the binding method/linkage remain reviewer decisions.
5. **`term1.a2.empirical-authorization/v1`** — a NEW proposal introduced by this work to make the
   ratification draft's grant binding machine-checkable; it is not text from the draft itself and
   must be ratified (or amended and ratified) before any use. The human wording in
   `TERM1_A1_EMPIRICAL_RATIFICATION_DRAFT.md` remains the governing owner-facing grant text.
   Attestation scheme, key-ID truncation ([:16], mirroring the bundle-producer convention) and
   the single-NUL-terminated (0x00) HMAC domain separators are proposed for review and must be
   frozen verbatim at ratification (fixed independent test vectors are pinned in the suite).
6. **`_producer_evidence`** in `verify_local_bundle.py` remains unconditionally
   `producer_compatibility_unproven` (pinned by test); the authenticated-manifest parser
   (`manifest_evidence.py`) remains unconnected.
7. **A1.2 review status** — the original delivery was rejected; R1 was published (`9e408b5`)
   and Central Engineering then issued **A1.2-R2** (evidence-boundary closure); the R2 corrections
   are synthetic-verified on Linux only; independent review and native Windows execution are
   outstanding.
8. **Evidence authenticity** — `term1.a2.empirical-evidence-envelope/v1` remains an UNRATIFIED
   proposal (domain, scheme, key-ID format, max size); it is not text from any ratified document
   and MUST be ratified (or amended) before any use. `build_evidence_envelope` only signs a strict
   parser-valid record; `parse_evidence_envelope` only verifies shape/binding/integrity against a
   caller-supplied expected boundary; **a valid HMAC envelope is never proof that any execution
   occurred and never authorizes A2**; no operational A2 admission parser exists or is authorized
   until its trust design is independently approved. Authority is separated by role:
   **authorization issuance** (who may grant the right to load/execute) and **evidence issuance**
   (who may attest an execution) are distinct roles with distinct keys and domains; NO shared
   protected key is proposed, and any future shared-key proposal must carry an explicit written
   justification of its trust implications for Central Engineering approval. A concrete future
   trusted-local provisioning and custody boundary is REQUIRED before any ratification: offline,
   operator-witnessed provisioning; distinct keys per role under owner-local protected directories
   (private ACLs, no copies outside the boundary); documented rotation and emergency revocation;
   an independently recorded high-water/ledger binding so a restored backup can never resurrect a
   revoked authorization; review-record binding for every use. No keys were created and no key
   material was accessed in this work.
9. **Historical marker provenance** — procedure boundary documented in
   `TERM1_A1_2_R1_HISTORICAL_MARKER_PROVENANCE_PROCEDURE.md`; status remains
   `UNRESOLVED`; a contemporaneous-admission alternative would change the proposed admission
   policy, requires separate owner ratification, and cannot be used to claim historical
   provenance or to open A2.

## 6. Proposed owner-ratification wording (for decision; not granted; nothing here ratifies)

Two independent decisions are requested when ready. Neither is requested to be signed by reading
this document; both require the completed independent review below.

### 6.1 Producer-evidence route (preserved; mandatory whenever the original manifest carries reviewed producer metadata — or when the amendment is ratified and original evidence is independently bound)

The governing text remains `docs/term1/TERM1_A1_PRODUCER_EVIDENCE_AMENDMENT_PROPOSED.md`.
Ratification would freeze: the `term1.producer-compatibility/v1` record exactly as proposed;
its HMAC domain and key-ID shape verbatim; the exact acceptable original-evidence kinds and the
binding mechanism to the actual producing execution; the independent-review attestation and key
lifecycle; and the failure-behavior contract (`producer_evidence_missing`,
`producer_evidence_malformed`, `producer_evidence_unauthenticated`,
`producer_evidence_unbound`, `producer_evidence_conflict`, `producer_evidence_tampered`,
`producer_version_mismatch` → fail before `joblib.load`).

### 6.2 Empirical compatibility route (conditional alternative; proves the artifact works with the tested runtime, nothing about history)

Ratification adopts the exact wording already drafted in
`docs/term1/TERM1_A1_EMPIRICAL_RATIFICATION_DRAFT.md` §1 (`AUTHORIZE-TERM1-A2-EMPIRICAL-COMPATIBILITY-V1: …`)
**together with** ratification (or amendment) of the two schemas in
`term1_ai_worker/empirical_authorization.py` (`term1.a2.empirical-authorization/v1`) and the
draft's `term1.a2.empirical-evidence/v1` — noting that in this candidate historical evidence
*issuance* is unconditionally closed (`historical_evidence_issuance_closed`) and ratification of
the schema alone would not create an issuer; any future issuance design requires its own
independently approved trust design. Suggested supplemental sentence to append to the grant
to cover the new proposed authorization record:

> "…and the machine-checkable authorization is recorded as `term1.a2.empirical-authorization/v1`
> with the exact reviewed 40-hex commit and tree, deployment, validity window, owner and reviewer
> identities, the artifact/source/panel and six digest binding, and the six candidate runtime
> pins; any deviation or expiry fails closed."

A pass under this route applies only to the exact artifact and exact tested environment; it does
not prove historical producer versions, historical reproducibility, clinical validity, A3, B or
any activation. Stop on any missing prerequisite, ambiguity or failure.

### 6.3 Independent review requests (R2)

- review the R2 implementation commit/tree recorded in the A1.2-R2 publication message (the R1 base is `9e408b5`);
- confirm `build_empirical_evidence_record`'s unconditional refusal is the correct closure of the R2-01 provenance defect, and that no production-shaped historical A2 issuer remains anywhere in the candidate;
- confirm the test-only schema fixture inside the test module is clearly labelled and never admissible as genuine evidence, and the R2-01 regression controls are adequate;
- confirm the R2-02 envelope contract is acceptable: builder round-trips through the strict parser and signs only parser output; every expected binding mandatory (no `None` identity; explicit `expected_reference_status` with symmetric digest semantics); omitting any expected value refuses with `empirical_evidence_conflict`; a valid HMAC is not proof of execution; no historical admission API exists;
- confirm the R2-02 negative controls (missing expected identity, reference downgrade/updodge, mismatched authorization, malformed records) are sufficient;
- confirm the R2-03 snapshot boundary is sound: bounded immutable-byte inventory established before any hashing/parsing; non-bytes/oversize/aggregate/unknown/planted-sentinel refusals; the same snapshot is used end-to-end including the staged handoff; synthetic packages carry `SYNTHETIC_PACKAGE_SOURCE_UNAUTHENTICATED`; the exact fixture-outcome inventory is enforced and cannot pass vacuously;
- confirm the R2-04 authority split (authorization issuance vs evidence issuance) and the required future trusted-local provisioning/custody boundary are correctly stated, and that the proposed shared-key ban (with explicit written justification required) is acceptable;
- confirm the R2-05 contemporary-admission prepared decision records the option space without executing, inferring or preferring either option, and leaves provenance `UNRESOLVED`;
- confirm the R2-06 forecast records CE's selection of Scenario M′ subject to final design review, the ORM-metadata-parity recommendation, and the six mandatory design corrections — with no migration authored, none executed, no revision reserved;
- confirm reuse of `from_verified_synthetic_bytes` as the only deserialization seam is acceptable and that it is documented as trusted-local path verification, not continuous custody;
- confirm the warnings-promoted-to-errors propagation contract (warnings keep identity) is sound;
- confirm `verify_local_bundle.py` remains unmodified and all unconditional refusals stand.

## 7. Next exact local verification procedure (owner-local, only after review + ratification)

**The one final owner-native synthetic verification procedure for the A1.2-R2 candidate is
`TERM1_A1_2_R2_OWNER_NATIVE_SYNTHETIC_VERIFICATION_PROCEDURE.md`** (native Python 3.12.9, synthetic
fixtures only, candidate-runtime check binding for real; not executed by Arena; records measured
runtime separately from Linux 3.11.2 monkeypatch-class results). The A1.2-R2 candidate MUST NOT be
considered verified-native until that procedure runs and passes. The real-bundle sequence below
remains gated on §6 decisions AND a separately granted A2 authorization and is NOT authorized:

Do not execute against the real bundle before §6 decisions and the A1.2 candidate's independent
review. When authorized, the exact sequence is:

1. Owner re-verifies the reviewed candidate: `git fetch`; `git rev-parse HEAD 'HEAD^{tree}'`;
   `git status --porcelain --untracked-files=all` must be empty; ancestry check against
   `cfc4a0b1c74a8aaf98187e6617879cb2d230dfba`; record both 40-hex values.
2. On the isolated Windows workstation (reusing — never recreating — `C:\Program Files\CardioAssist-A1-Python3129\python.exe`, the custodian venv and the disposable `.\cai-a1-stage-worker`), rerun the accepted A1.1-R2 native procedure from a clean lab root `E:\CardioAssist-A1-R2-Lab` per
   `docs/term1/TERM1_A1_1_R2_WINDOWS_PROTECTED_STAGING_RUNBOOK.md`; require exit 0,
   `overall_status==PASS`, 192 passed / 4 deselected / 0 skipped, `pins` per the runbook.
3. Verify `pip check` in the protected worker environment; record Python 3.12.9 and the five pins
   exactly; stop on any deviation.
4. Fabricate (never copy) the synthetic A1.2 fixture set and execute the new synthetic module
   tests natively: `python -m pytest tests/experiments/test_term1_conditional_historical.py -q`
   plus the capture/handoff/admission suites; require all-pass, 0 skipped; record exact counts.
5. Only after §6 ratification: bind the historical bundle read-only at
   `CARDIOASSIST_LOCAL_TRUSTED_ROOT`/`CARDIOASSIST_LOCAL_BUNDLE_DIR`/`CARDIOASSIST_LOCAL_HMAC_KEY_PATH`
   as in `docs/term1/TERM1_A1_WINDOWS_A2_CONDITIONAL_RUNBOOK.md`, run the conditional pipeline in
   a dry, evidence-only mode producing the sanitized `term1.a2.empirical-evidence/v1` record or
   the producer-evidence verdict; capture only sanitized aggregates; independent reviewer
   validates commit/tree, identity, six digests, pins, custody attestations and the evidence
   record; stop on any refusal code.
6. Any failure ⇒ `NOT_RUN`/blocked as applicable; no override, no retraining, no substitution, no
   partial publication.

## 8. Remaining blockers (owner/reviewer decisions or evidence)

- B-A1.2-1: independent review of the A1.2-R2 candidate tree (this implementation) — pending Central Engineering.
- B-A1.2-2: native Windows execution of the A1.2 suite — NOT_RUN.
- B-A1.2-3: ratification (or amendment) of `term1.producer-compatibility/v1` and/or the empirical
  authorization/evidence schemas — owner decision, pending §6 review.
- B-A1.2-4: historical marker provenance — UNRESOLVED; requires independently established original
  custody-chain evidence; out of Arena's reach.
- B-A1.2-5: historical `POST_RUN_ACCEPTANCE.json` remains unsigned; no quarantine event recorded.
- B-A1.2-6: verified byte-stable loading boundary for the historical artifact — the reviewed
  synthetic seam exists and is the ONLY sanctioned deserialization interface (A1.2-R1); the
  historical artifact itself stops at `historical_loading_not_ratified`;
  `verified_byte_loader_not_implemented` in `verify_local_bundle.py` stands.
- B-A1.2-8: contemporary-admission alternative for the historical marker — prepared as ONE owner
  decision in `TERM1_A1_2_R2_CONTEMPORARY_ADMISSION_OWNER_DECISION.md`; a policy CHANGE requiring
  separate owner ratification; must record "historical provenance: UNRESOLVED"; not executed, not
  inferred, not opened by A1.2-R2.
- B-A1.2-9: evidence-envelope ratification (or amendment) — owner/reviewer decision; no A2
  admission parser is authorized until its trust design is independently approved; historical A2
  evidence issuance is CLOSED in this candidate (`historical_evidence_issuance_closed`) and any
  future issuer requires its own independently approved trust design.
- B-A1.2-10: trusted-local provisioning/custody boundary for the (still unratified) HMAC trust
  model — required before ANY ratification of the authorization/evidence schemas; distinct
  authorization-issuance vs evidence-issuance keys; no shared protected key absent explicit,
  written, CE-approved trust justification; high-water/ledger binding against backup-restore
  resurrection; no keys created in this work.
- B-A1.2-7: A3/B remain unauthorized; `tr_result_insert_forbidden` remains armed; no Alembic
  revision reserved (see `docs/term1/TERM1_A1_4_MIGRATION_DEPENDENCY_FORECAST.md`).

## 9. Changed files (this workstream)

A1.2-R4 corrections (fixture registration; building on `a7aefa0`):
`tests/experiments/test_term1_native_candidate_runtime.py` (import `synth_manifest`;
nothing else changed), `tests/experiments/test_term1_conditional_historical.py`
(`test_native_candidate_module_fixture_closure` — platform-independent transitive
fixture-registration regression), NEW `docs/term1/TERM1_A1_2_R3_NATIVE_EXECUTION_FIXTURE_FAILURE.md`
(preserved owner-native failure record), `docs/term1/TERM1_A1_2_R2_OWNER_NATIVE_SYNTHETIC_VERIFICATION_PROCEDURE.md`
(updated expected counts). No production Python, dependency, runtime pin, migration,
custody or schema changes.

A1.2-R3 corrections (R3-01/R3-02, building on `eae2fc9`):
`term1_ai_worker/empirical_authorization.py` (`verdict()` refuses with
`synthetic_verification_failed` unless every required execution control is exactly
true; `REQUIRED_SYNTHETIC_CONTROLS` / `OUT_OF_SCOPE_CONTROLS` exported),
`term1_ai_worker/conditional_historical.py` (orchestrator refuses
`fixture_inventory_mismatch` before report construction; measured-runtime dict
revalidated against the exact pins; R3 module-docstring notes),
`tests/experiments/test_term1_conditional_historical.py` (mocked-runtime labels;
`test_incompatible_runtime_refuses_before_deserialization[raises|wrong_values]`;
`test_orchestrator_rejects_malformed_numerical_results[6 payloads]`;
`test_synthetic_report_verdict_refuses_failed_required_controls`; 71 → 76 tests),
`tests/experiments/test_term1_native_candidate_runtime.py` (NEW — native acceptance
selection, 5 tests, zero monkeypatching, skips off-candidate),
`docs/term1/TERM1_A1_2_R2_OWNER_NATIVE_SYNTHETIC_VERIFICATION_PROCEDURE.md` (updated to
the actual implementation: native selection 5 passed / else 5 skipped; combined 81
passed; portable module labelled mocked-runtime corroboration).

A1.2-R2 corrections (R2-01…R2-10, building on `9e408b5`):
`term1_ai_worker/empirical_authorization.py` (`AuthenticatedExecution`→`SyntheticExecutionReport`
with provenance-enforcement `__post_init__`; `build_empirical_evidence_record` unconditionally
closed; envelope builder strict round-trip; envelope parser mandatory expected boundary incl.
`expected_reference_status`; symmetric reference semantics; `_conflict` refusals preserved; module
docstring: authority separation + future provisioning/custody boundary + closed-issuance notice),
`term1_ai_worker/conditional_historical.py` (snapshot boundary `snapshot_captured`; exact outcome
inventory `expected_fixture_inventory`; `SYNTHETIC_PACKAGE_SOURCE_UNAUTHENTICATED` report identity;
snapshot threaded through stages incl. staged handoff; module docstring corrections),
`ai/inference.py` (seam docstring: trusted-local path verification, not continuous custody),
`tests/experiments/test_term1_conditional_historical.py` (57 → 67 tests; test-only schema fixture
replaces PASS-minting helper; R2-01/R2-02/R2-03 regression controls).

A1.2-R2 documents: this file (R2 revision); `docs/term1/TERM1_A1_4_MIGRATION_DEPENDENCY_FORECAST.md`
(R2 revision — CE-SELECTED Scenario M′, ORM-parity recommendation, six mandatory design
corrections); `docs/term1/TERM1_A1_2_R2_CONTEMPORARY_ADMISSION_OWNER_DECISION.md` (new — the one
prepared owner decision); `docs/term1/TERM1_A1_2_R2_OWNER_NATIVE_SYNTHETIC_VERIFICATION_PROCEDURE.md`
(new — the one final owner-native synthetic procedure; not executed).

A1.2-R1 corrections (commit `c37b86a`, building on `42a3751`/`0ccb422`):
`term1_ai_worker/empirical_authorization.py` (expected deployment/owner/reviewer boundary
binding; `ExecutionControls`/`AuthenticatedExecution`; evidence envelope; refusal-taxonomy
consistency), `term1_ai_worker/conditional_historical.py` (six-digest binding; manifest-identity
before load; synthetic-only eligibility; byte-bound seam reuse; caller loader REMOVED),
`tests/experiments/test_term1_conditional_historical.py` (32 → 57 tests).

A1.2-R1 documents: this file; `docs/term1/TERM1_A1_4_MIGRATION_DEPENDENCY_FORECAST.md` (revised —
Scenario N NOT adopted; honest N′/M′ comparison; CE-preferred dormant scaffold subject to an
integration design); `docs/term1/TERM1_A1_2_R1_HISTORICAL_MARKER_PROVENANCE_PROCEDURE.md` (new —
F06 boundary; historical provenance UNRESOLVED).

New (A1.2 base): `term1_ai_worker/strict_json.py`, `term1_ai_worker/producer_compatibility.py`,
`term1_ai_worker/empirical_authorization.py`, `term1_ai_worker/conditional_historical.py`,
`tests/experiments/test_term1_conditional_historical.py`,
`docs/term1/TERM1_A1_1_R2_NATIVE_SYNTHETIC_ACCEPTANCE.md`,
`docs/term1/TERM1_A1_2_CONDITIONAL_HISTORICAL_BUNDLE_VERIFICATION.md` (this file),
`docs/term1/TERM1_A1_4_MIGRATION_DEPENDENCY_FORECAST.md` (A1.4 forecast).

Modified: `docs/term1/TERM1_A1_1_R2_WINDOWS_PROTECTED_STAGING_RUNBOOK.md` (status header only).

Untouched, intentionally: `term1_ai_worker/verify_local_bundle.py`, `captured_bundle.py`,
`staged_integrity.py`, `verified_bytes.py`, all `windows_*` custody modules, `ai/` tree,
`backend/` tree, all migrations, all historical failure/review documents, `AGENTS.md`.

## 10. Governance snapshot (unchanged)

`A1_1=ACCEPTED_SYNTHETIC_NATIVE` · `A1_2=NATIVE_VERIFICATION_BLOCKED_FIXTURE_SETUP` · `HISTORICAL_MARKER_PROVENANCE=UNRESOLVED` ·
`HISTORICAL_ADMISSION=CLOSED` · `A1=INCOMPLETE` · `A2=NOT_RUN` · `A3=NOT_AUTHORIZED` ·
`B=NOT_AUTHORIZED` · `C3=READINESS_ONLY` · `A3_DDL=NOT_AUTHORIZED` · `CLINICAL_DEPLOYMENT=NOT_CLAIMED`.
No historical artifact access; no operational deserialization; no inference activation; no database
migration; no real inference activation; no patient-visible score; no merge.
