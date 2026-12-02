# Term 1 — A2 Protected Operational Admission Candidate (Arena 3)

**Status: `CANDIDATE_PUBLISHED_FOR_CENTRAL_ENGINEERING_REVIEW`.** A bounded, reviewable
candidate for the remaining protected operational loading seam. It is **not** an A2
execution, **not** an admission, **not** an authorization, **not** a ratification and
**not** a merge. Nothing here moves a governance state.

- **Governance (unchanged, carried verbatim in every record this candidate emits):**
  `HISTORICAL_ADMISSION=CLOSED` · historical provenance `UNRESOLVED` · marker provenance
  `UNRESOLVED` · historical producer versions `UNPROVEN` · `A2=NOT_RUN` · `A3=NOT_AUTHORIZED`
  · `B=NOT_AUTHORIZED` · legacy historical evidence issuance `CLOSED` · CA-R5 proposal-only.
- **Scientific scope (unchanged):** the original five-feature panel `da_a2_resting_v1`
  v`1.0.0`, the existing scientific contract, no retraining, no recalibration, no new
  dataset, no alternative model, no external API, no cloud inference.
- **Artifacts used for testing:** explicitly FABRICATED synthetic development packages and
  the A1.2 fabricated accepted-inventory twin, with test-only keys. The owner's real D-047
  bundle, the real producer key and all real evidence were never accessed, copied, listed,
  deserialized or requested.
- **Evidence classes in this document are labelled explicitly** (§5): executed Linux,
  simulated/fabricated, pending native Windows, pending owner policy decision, pending
  actual A2 execution.

---

## 1. Identities

| Item | Value |
|---|---|
| Repository | `Muhammed-Fathi/CardioAssist-AI` |
| Frozen unified source branch | `arena/4cda2423-cardioassist-ai` (unmodified) |
| Previously accepted branch | `arena/7f525839-cardioassist-ai` (unmodified, not merged) |
| Required starting HEAD | `1e5ada7e1f120d38012c3315c570d804ec80b683` — **verified** |
| Required starting tree | `536ff39cca07b4bce4ff5b3104a027091eccb044` — **verified** |
| Worktree at start | clean (`nothing to commit, working tree clean`) |
| Execution branch used | `arena/b7a7d9ec-cardioassist-ai` (platform-assigned, branched from the required starting commit) |
| Proposed publication branch | `review/term1-a2-protected-admission` — **NOT created** |
| Push | **not performed** (no merge, no force-push, no history rewrite) |
| Published commit / tree | *intentionally left to the delivery report*: committed on the execution branch, HEAD/tree recorded in the return message |

### 1.1 Branch identity mapping — returned for Central Engineering approval

Pre-flight rule 2.4 applies. The execution platform binds this session to exactly one
branch (`arena/b7a7d9ec-cardioassist-ai`, branched from
`1e5ada7e1f120d38012c3315c570d804ec80b683`) and the session may not create, switch to or
push any other branch. The requested publication branch therefore cannot be produced from
here. **Exact mapping for approval:**

```
requested : review/term1-a2-protected-admission
actual    : arena/b7a7d9ec-cardioassist-ai
base      : 1e5ada7e1f120d38012c3315c570d804ec80b683 (tree 536ff39cca07b4bce4ff5b3104a027091eccb044)
```

No work was performed on any other branch. If Central Engineering requires the literal
name, the branch must be created by the platform (or by an operator) from the base above
and this candidate replayed onto it — the content is identical and history is linear.

---

## 2. Changed-path inventory

Two new files, no modification of any accepted file:

```
term1_ai_worker/admission_candidate.py                 (new, ~1,000 lines)
tests/experiments/test_term1_a2_admission_candidate.py (new, 43 tests)
docs/term1/TERM1_A2_PROTECTED_ADMISSION_CANDIDATE_20261202.md (this document)
```

Untouched by construction (asserted in the suite, not merely claimed):

`term1_ai_worker/verify_local_bundle.py` · `conditional_historical.py` ·
`protected_loading_seam.py` · `producer_compatibility.py` · `empirical_authorization.py` ·
`empirical_compatibility.py` · `captured_bundle.py` · `staged_integrity.py` ·
`windows_bundle_capture.py` · `windows_custody.py` · `windows_protected_staging.py` ·
`windows_stage_security.py` · `windows_stage_worker_probe.py` · `synthetic_ipc_harness.py`
· `synthetic_ipc_worker.py` · `integration_candidate.py` · `contemporary_admission_candidate.py`
· `scientific_wire.py` · `lime_wire.py` · `independent_checks.py` ·
`synthetic_verification.py` · all of `ai/` · all of `backend/` · all schemas, migrations,
served APIs, the C3 workflow and the Streamlit plan.

---

## 3. What was actually implemented (the minimum remaining delta)

The accepted seam composes the chain for fabricated synthetic development packages and
then stops at three points that cannot produce an operational admission record. The
candidate replaces exactly those three points, and nothing else.

### 3.1 Delta 1 — route-neutral provenance carriage

`run_protected_loading_candidate()` hard-codes `provenance="synthetic_fixture"` for its
custody leg and replays `provenance="historical_artifact"` only to *record* the refusal.
`admission_candidate.run_admission_candidate()` takes `provenance` and `route` as **inputs
from the caller's trust boundary** and hands them to the accepted
`conditional_historical.evaluate_conditional`. The accepted historical gate keeps its exact
place and its exact code: `historical_artifact` ⇒ `historical_loading_not_ratified` **before
any deserialization**, and the loader is asserted never to be entered (§5, negative
controls). The empirical route keeps its accepted `empirical_authorization_missing`
refusal.

### 3.2 Delta 2 — injected exact-bytes loader with continuous buffer custody

The accepted seam's loader is the synthetic-only
`ResearchCadPredictor.from_verified_synthetic_bytes`, which (a) calls
`verify_trusted_local_bundle` — a **call-time pathname re-verification** — and (b) is
synthetic-eligibility-only. The candidate adds the missing mechanism, not a new
verification architecture (CA-ADM-04):

- **`BufferStore`** — the exact bytes, captured once, held immutably for the whole run,
  carrying the accepted custody class (`NATIVE_HANDLE_PINNED` via the accepted
  `WindowsBundleCapture`, or the explicit, labelled `SIMULATED_CAPTURE_BYTES` test double).
  `BufferStore.__fspath__` / `.open()` **raise** `pathname_fallback_prohibited`: a pathname
  fallback is a structural refusal, not a convention.
- **`BufferLoader`** — the only loader interface the seam will call; it receives the store
  and nothing else, and a loader that declares a pathname dependency
  (`materializes_from_buffers=False`) or a non-buffer label is refused at construction.
- **`bufferstore_loader()`** — materializes the predictor from **those buffers only**, at
  the accepted `joblib.load` point (`io.BytesIO(store.getvalue("model.joblib"))`), after
  re-asserting the pinned manifest digest and all six sibling digests **from the same
  buffers**, and after re-checking synthetic-only eligibility. No pathname is opened after
  capture, and the record proves it (`cleanup.pathname_opened_after_capture = false`,
  `cleanup.loader_invocations`).

**Honest limitation, stated up front:** this demonstrates *no-pathname-fallback* on the
deserialization boundary. It does **not** by itself establish *native two-account,
Job-Object, continuous-custody* custody — that is the accepted `windows_*` component
family, native-Windows only, and it is **not exercisable in this environment**. The
candidate refuses rather than downgrades: `native_capture()` on a non-Windows host raises
`windows_required` (§5, negative control).

### 3.3 Delta 3 — honest two-route evidence classification

The accepted boundary admits a **load** only for the `synthetic_package` profile. A
marker-bearing accepted-inventory bundle is real-shaped and is refused at the accepted
step-8 eligibility gate (`synthetic_eligibility_not_authenticated`). The candidate records
that refusal rather than bypassing it, and therefore has exactly two routes:

| Route | Artifact | What is proven | What is NOT claimed |
|---|---|---|---|
| **LOAD** (`FABRICATED_DEVELOPMENT`) | synthetic development package | authenticated manifest identity, six authenticated sibling digests, measured runtime pins, warnings-strict scope entered before the load, buffer-only deserialization, executed scientific battery, cleanup | an authenticated **source** digest (the synthetic package has none — `source_digest_binding: NOT_AUTHENTICATED_SYNTHETIC_PACKAGE`) and the manifest-substitution control (**`CONTROL_NOT_APPLICABLE`**, never PASS) |
| **BINDING-ONLY** (`FABRICATED_INVENTORY_BINDING_ONLY`) | fabricated accepted-inventory twin | authenticated manifest identity, six authenticated sibling digests **and** the authenticated source digest, marker consistency, complete identity binding, runtime pins | any deserialization or scientific execution (`deserialization_exercised: false`, `scientific.status: NOT_EXERCISED`) |

`EVIDENCE_BINDING` is a frozen table, and `record_digest` is a domain-separated digest over
`{evidence_class, evidence_binding, artifact, route, controls, scientific}`, so a
FABRICATED record cannot be re-badged as an owner-local one without breaking the digest
(§5, asserted). `OWNER_LOCAL_PENDING_REVIEW` is deliberately **absent** from
`EVIDENCE_BINDING` until a grant exists.

### 3.4 Delta 4 — the two §12 preparation bindings the accepted evaluator omits

Delivery package §12 promises `producer_key_not_in_owner_custody` (§4.1.3, §12.2 item 3)
and an artifact-identity binding; the accepted evaluator emits neither. The candidate adds
them **without touching the accepted evaluator and without importing it** (the accepted
seam's own suite forbids any other module from importing it — a constraint discovered and
honoured during this work):

- `augment_a2_preparation(accepted_report, ...)` takes an **already-computed** accepted
  report, returns an accepted report **of the same type**, returns an accepted refusal
  **unchanged**, and adds exactly: self-minted receipts ⇒
  `genuine_producer_evidence_unavailable`; producer-key custody unstated ⇒
  `producer_key_custody_unstated`; not in custody ⇒ `producer_key_not_in_owner_custody`;
  empirical route without the three owner-policy inputs ⇒
  `empirical_route_requires_owner_ratification`; non-canonical ratification token ⇒
  `empirical_alternative_not_ratified`. `AUGMENTATION_ONLY_CODES` is the closed set of the
  four codes this layer owns — it never shadows an accepted code.
- `default_route_interface(route, ...)` returns the **shape** a future owner-local evidence
  producer must fill: every evidence-bearing value is `None` and `self_minted` is `True`,
  so the shape can never pass as genuine evidence.
- `ROUTE_DELTA` is the route-specific remaining work as **data** (§8).

### 3.5 Reused accepted components (imported, never modified)

`windows_bundle_capture.WindowsBundleCapture` (handle-pinned capture) ·
`captured_bundle.verify_captured_bytes` (manifest HMAC + marker + six-sibling integrity) ·
`conditional_historical` (snapshot bounds, quarantine fast path, authenticated-manifest
parse, complete identity binding, evidence route, exact runtime pins, warnings-strict
scope, synthetic eligibility, `Refusal` codes) ·
`producer_compatibility.parse_producer_compatibility_record` (the accepted parser — **no
second parser exists in the candidate**) · `empirical_authorization` (exact pins; the
legacy issuer remains an unconditional refusal) · `empirical_compatibility.candidate_runtime`
(measured runtime) · `independent_checks.verify_numerics` (exact 32-coalition oracle,
raw + calibrated log-odds, tolerance 1e-7) ·
`synthetic_verification.verify_fixed_synthetic_fixtures` (four fixed fabricated fixtures,
missingness abstention, repeatability, LIME withholding) ·
`scientific_wire.project_scientific` + `backend/app/term1_c2/proposed_response` (strict wire
validation) · `lime_wire` / `lime_evidence` (registered quality policy
`910e574f…6e61`) · `synthetic_ipc_harness` + `synthetic_ipc_worker` +
`integration_candidate` (the isolated worker and its bounded authenticated loopback
transport) · `ai.inference.ResearchCadPredictor._construct_from_sources` (the accepted
constructor, fed from buffers) · `ai.packaging.VerifiedBundleDescriptor`.

### 3.6 Scientific contract exercised (not re-implemented)

Same-model calibrated research score; grouped LinearSHAP (`linear_shap_interventional`,
`calibrated_log_odds`); independent **exact-coalition** LinearSHAP re-verification
(`coalitions_evaluated == 32`, additivity, calibration linkage); genuine LIME quality policy
with withholding (`WITHHELD_QUALITY_NOT_MET` ⇒ zero weights projected); four fixed
deterministic fabricated fixtures with missingness abstention and repeatability; the
isolated worker performs the real inference in a separate process, and the parent validates
the **actual** response bytes. Zero runtime database persistence; cleanup proof includes
worker reaping **and** stream closing (a child-process pipe leak found and fixed during this
work).

---

## 4. Focused observed test results (executed)

Environment: Linux, Python **3.11.2**, `/tmp/venv-t3` with numpy 1.26.4, scipy 1.15.3,
scikit-learn 1.6.1, joblib 1.4.2, threadpoolctl 3.6.0, pytest 9.0.3. `-W error` is the
repository's CI discipline and is reported where used.

| Suite | Command | Result |
|---|---|---|
| New candidate | `pytest tests/experiments/test_term1_a2_admission_candidate.py -q -W error` | **43 passed** |
| Affected boundaries (new + accepted) | the new suite + `test_term1_protected_loading_seam.py`, `test_term1_conditional_historical.py`, `test_term1_verified_byte_loader.py`, `test_term1_captured_bundle.py`, `test_term1_contemporary_admission_candidate.py`, `test_term1_a1_3_authenticated_ipc.py`, `test_term1_manifest_evidence.py`, `test_term1_staged_integrity.py` | **219 passed** |
| Operational model-artifact admission | `pytest tests/backend/test_model_artifact_admission.py -q` | **177 passed** |
| Whole `tests/experiments` baseline (HEAD, no candidate) | `pytest tests/experiments -q -W error` | 1563 passed, 44 failed, 36 errors, 20 skipped |
| Whole `tests/experiments` with candidate | same | 1607 passed (= +44), 43 failed, 37 errors, 20 skipped |

**Baseline-vs-candidate delta: zero regressions.** The baseline 44 failures / 36 errors are
pre-existing in this container (environmental: `-W error` interactions and native-Windows
skips/errors that also fail without this work); the candidate's presence converts no
baseline pass into a failure. The one moving error count is
`test_term1_a1_3_isolated_ipc.py::test_response_size_cap_refused_by_client`, a socket-timing
test that is order-sensitive and also fails without this work.

Also observed, unchanged from the accepted package in this container (they are **not**
regressions of this work): `test_term1_protected_loading_seam.py::test_full_chain_positive_path`
errors and `::test_runtime_gate_is_measured_not_asserted` fails because this host's measured
runtime is Python 3.11.2, not the pin `3.12.9`; `test_term1_contemporary_admission_candidate.py::test_full_disabled_candidate_run`
fails for a pre-existing reason in `integration_candidate`'s worker-request path under this
container's ordering. Both reproduce at HEAD without any file from this candidate.

### 4.0 EVIDENCE-RECORD CORRECTION (D-SEAM-1 review, 2026-12-02)

The rows above are **not** a clean regression result and must not be read as one.
Corrected statement of fact:

* The whole-suite run **with** this candidate failed: **43 failed / 37 errors**
  (1607 passed). "Zero regressions" refers only to the *comparison against the
  baseline*, never to the cleanliness of the run. There is no clean full-suite
  result in this container, at baseline or with the candidate.
* Failures and errors are concentrated in **two files** and are **environmental**,
  not caused by this candidate: `test_research_evidence.py` (25 errors + 1 failure)
  and `test_rh04_report_assembly.py` (10 errors). Cause, measured:
  `importlib.metadata.PackageNotFoundError: No package metadata was found for
  openpyxl`. Installing `openpyxl` into the measurement venv makes both files pass
  **47 passed**, which confirms the cause and rules out a product defect.
* The remaining `-W error` failures are **native-Windows / ordering** items that
  fail identically at baseline (measured below in the corrective run), including
  `test_term1_protected_loading_seam.py::test_full_chain_positive_path` (error) and
  `::test_runtime_gate_is_measured_not_asserted` (fail: host runtime is 3.11.2, not
  the 3.12.9 pin).

Corrective measurements taken during the D-SEAM-1 session (**superseding** the two
whole-suite rows above):

| Suite | Command | Result |
|---|---|---|
| Whole `tests/experiments`, candidate present | `pytest tests/experiments -q` | **1699 passed, 1 failed, 35 errors**, 20 skipped (599 s) — 26 of those are the missing-`openpyxl` errors |
| Whole `tests/experiments`, `-W error`, candidate present | `pytest tests/experiments -q -W error` | **1704 passed, 41 failed, 2 errors**, 20 skipped (565 s) |
| The six files behind those 41 failures, **baseline** (no candidate files) | same six files, `-W error` | **148 passed, 41 failed, 2 errors** — identical |
| The six files behind those 41 failures, **candidate** | same six files, `-W error` | **41 failed, 2 errors** — identical, and **0** references to the new module |

Conclusion, stated precisely: **no pass/fail transition is attributable to this
work** (the failing set is byte-identical between baseline and candidate), and the
full suite is **not** green for environmental reasons that predate it. Only the
two `openpyxl` files have an identified, removable cause.

### 4.1 What the 43 tests actually establish (grouped)

1. **Positive LOAD route** — full chain on the fabricated development package: evidence
   class, binding scope, six sibling digests, 32 coalitions, additivity, SHAP sum check,
   four fixtures, LIME status/withholding, governance constants verbatim, zero database, no
   pathname after capture.
2. **No pathname fallback** — `BufferStore` fspath/open refusal; pathname-declaring loader
   refusal; loader receives the store; loader ordering (`load` precedes `scientific`);
   the single write is hash-only and confined to the caller's disposable artifact root.
3. **Fail-closed negative controls** — tampered sibling (loader never entered); identity
   mutation (`manifest_sha256`, `model_id`, `panel_version`); evidence-key reuse and missing
   record; historical provenance (loader never entered, exact
   `historical_loading_not_ratified`); empirical route without authorization; measured
   runtime mismatch (unpatched, this host refuses `runtime_pin_mismatch`); native capture
   refuses with `windows_required` (no silent downgrade).
4. **Six-sibling + source binding** — every one of the seven inventory files substituted ⇒
   refused before load; the BINDING-ONLY route proves the authenticated source digest and the
   recorded accepted profile refusal.
5. **Isolated worker / IPC (REAL-IPC)** — a real separate process, real ML, bounded
   authenticated loopback; capture-derived identity equals the worker's own identity; a
   parent-side identity the worker does not attest is refused (by the accepted validator
   and/or `worker_identity_mismatch`); a non-echoed sibling digest is refused; the worker is
   reaped and its streams closed.
6. **Repeatability / cleanup / zero persistence** — two runs produce an identical
   `record_digest`; no sqlite module is even imported; one file written; a binding path
   outside the artifact root is refused.
7. **Fabricated ≠ operational** — the record digest binds the evidence class; no
   owner-local class exists; the record is unsigned and grants nothing
   (`admission_granted: false`, no signature/attestation field).
8. **Structural boundaries** — no operational module imports the candidate; the candidate
   reads no environment variable, exposes no CLI, holds no switch; the operational
   verify-only refusals are byte-intact and in order; the legacy issuer stays closed.
9. **A2 preparation composition** — accepted refusals are never relaxed; the §4.1.3 custody
   condition is explicit; the accepted parser owns identity conflicts; READY-pending-owner-
   execution still issues and manufactures nothing; empirical route needs owner ratification
   and the delta is data; self-minted receipts are not evidence.

### 4.2 MOCKED-RUNTIME labelling (R3-01)

The exact-pin runtime gate (`candidate_runtime`) requires Python 3.12.9 on the execution
host. On this non-owner host the positive-path tests run under the **accepted
MOCKED-RUNTIME discipline** (a function-scoped monkeypatch of
`empirical_compatibility.candidate_runtime` in the test module only; the candidate never
patches anything). **Mocked-runtime results are never native evidence.** The
measured-runtime gate itself is tested **without** any patch
(`test_runtime_pin_mismatch_refused`, guarded by `_assert_unpatched`).

---

## 5. Remaining verification requirements

### 5.1 Pending native Windows evidence (owner environment, Python 3.12.9)

| # | Requirement | Why it cannot be satisfied here |
|---|---|---|
| W-1 | `pytest tests/experiments/test_term1_a2_admission_candidate.py -q -W error` on the owner host, recording the native exit code, summary line, HEAD + tree, and interpreter version | the exact-pin gate needs 3.12.9; mocked-runtime is not native evidence |
| W-2 | The same suite with **no** monkeypatch at all, so the positive LOAD path is native (the `mocked_runtime` fixture is redundant on the owner host and proves the pins measure) | idem |
| W-3 | `ac.native_capture(...)` against a fabricated bundle inside a two-account protected root, proving `WindowsBundleCapture` pinning end-to-end into `BufferStore`, plus the reparse/ACL/hardlink refusals | `windows_required` off-Windows; needs real NTFS ACLs and two accounts |
| W-4 | The isolated-worker leg under the accepted Job-Object/two-account discipline | needs the accepted native staging components |
| W-5 | Re-run of the accepted native suites **only if** Central Engineering requires it; this candidate touched none of their files | not required by this work (and deliberately not repeated) |

Disposable-database discipline: every database in these runs is a pytest `--basetemp`
SQLite file under `%TEMP%`; reports are preserved outside the disposable basetemp before the
single recursive deletion (delivery package §3.3 stands unchanged).

### 5.2 Pending owner policy decisions (blocking, not technical)

- **D-A2-1** — adopt the producer-evidence route (§10.1 of the delivery package). Unchanged.
- **D-A2-2** — alternatively ratify the owner-issued empirical-evidence route (§8.2 here).
- **D-SEAM-1 (new, and the only new decision this candidate raises):** the scoped
  independent review of *this* seam — specifically (i) the buffer-only loader's
  integrity-from-buffers argument (manifest HMAC + six sibling digests over the exact
  buffers, plus synthetic-only eligibility re-check), (ii) the host-isolation obligations it
  deliberately does **not** claim, and (iii) whether the LOAD and BINDING-ONLY routes should
  be unified on the real historical artifact (see §6.3). No part of this candidate is
  operational before that review.

### 5.3 Pending actual A2 execution

`A2=NOT_RUN`. No owner artifact, key or evidence was touched; no A2 command was executed;
no A3/B activation occurred.

---

## 6. Exact remaining route-dependent delta

### 6.1 Producer route — prerequisites (each independently necessary)

1. Genuine independent producer evidence exists and verifies through the **accepted** parser
   (`parse_producer_compatibility_record`, `require_candidate_pins=True`). Today: not
   established (owner discovery in progress).
2. Owner grant `VERIFY-TERM1-A2-REAL-CLEVELAND-BUNDLE-V1` written at the exact 40-hex
   commit, naming the producer route.
3. The 2026-10 producer HMAC key is in owner-local read-only custody inside the two-account
   boundary; if absent ⇒ `producer_key_not_in_owner_custody`, STOP. The custody attestation
   (`in_owner_custody` + `custody_ref`) must be produced **outside** this candidate.
4. The real bundle is in owner-local two-account custody at the exact pins (manifest
   `089f931b…5d4a`, source `a74b7efa…7c8`, panel contract `c18ad4cd…57b8`).
5. Exact runtime pins measure on the owner host (Python 3.12.9 + the five research pins).
6. Native verification §5.1 complete, plus the scoped seam review D-SEAM-1.
7. Every emitted record carries `historical provenance: UNRESOLVED` and
   `marker provenance: UNRESOLVED` verbatim.

**Implementation delta on the producer route: none in verification.** The parser, the six
sibling binding, the pins, the strict scope, the scientific battery and the record shape all
exist and are tested. What is missing is *evidence and authority*, not code.

### 6.2 Empirical route — ratification requirement and implementation delta

**Requirement (exact):** explicit owner ratification of an empirical-evidence **issuance
authority**, bound to the exact artifact identity, the exact candidate pins and the exact
commit, independently reviewed. That ratification is **not** granted, not implied and not
seeded here. Until it exists, `augment_a2_preparation` refuses
`empirical_route_requires_owner_ratification` and the accepted evaluator refuses first with
the same code.

**Implementation delta after ratification (deliberately minimal, already specified as
data in `ROUTE_DELTA["empirical"]`):**

- supply the three `EMPIRICAL_RATIFICATION_INPUTS` (`route_ratification_token`,
  `issuance_authority_id`, `ratified_commit`) from owner custody into
  `augment_a2_preparation` — **no new parser, no new evidence format, no new key ceremony**;
  the accepted `parse_empirical_authorization_record` and the accepted six-sibling binding
  already verify the record;
- **not implemented and not to be implemented before the decision:** the issuance authority
  itself, its keys, its ceremony, its revocation and its high-water anchor (CA-R5 /
  delivery package §8 CAND-AMEND-02/03/04 remain unimplemented by design).

### 6.3 The one genuinely open technical question (raised, not decided)

Neither route currently proves **accredited source binding and executed load on the same
artifact in one run**:

- the LOAD route executes science but its synthetic artifact has **no authenticated source
  digest**;
- the BINDING-ONLY route authenticates the source digest but cannot load, because the
  accepted designed-deserialization seam carries a real-shaped-profile refusal.

Unifying them on the historical artifact is precisely the continuous-custody deserialization
seam of design §7.2 — one reviewed change, owned by D-SEAM-1. This candidate does not
attempt it, does not weaken the refusal, and does not present the two routes as equivalent.
That is the honest remaining gap, and stating it is part of the deliverable.

---

## 7. Proposed owner-local procedure after Central Engineering acceptance

Nothing below was executed. This is the sequence that would follow acceptance, and it
fails closed at every step.

1. **Pin the review.** Record the accepted commit/tree of the reviewed candidate; verify
   `git rev-parse HEAD`, `HEAD^{tree}` and a clean worktree on the owner workstation; verify
   Python 3.12.9 and the five research pins (`pip check` + `pip freeze` recorded verbatim).
2. **Custody assertions (read-only, no deserialization).** Confirm two-account custody of
   the real bundle at the exact pins; confirm the producer key path is read-only, inside the
   boundary, never printed, never copied. If the key is absent ⇒
   `producer_key_not_in_owner_custody` and STOP.
3. **Preparation classification (verify-only).** Compose the accepted evaluator with
   `augment_a2_preparation`, supplying the genuine producer record, the owner custody
   attestation and the measured runtime. Expected today: BLOCKED
   (`genuine_producer_evidence_unavailable` or `producer_key_custody_unstated`) naming the
   empirical alternative. `READY_PENDING_OWNER_LOCAL_EXECUTION` would still not execute
   anything.
4. **Scoped seam review (D-SEAM-1) of the buffer-only loader and native capture.** Then, and
   only then, a separately reviewed native capture → `BufferStore` → `BufferLoader` run on
   the real bundle under the accepted two-account/Job-Object boundary, with the
   warnings-strict scope entered before the load, the fixed fabricated fixtures, the exact
   32-coalition oracle, LIME policy/withholding, repeatability, missingness and the refusal
   battery.
5. **Evidence.** The emitted record is **unsigned** for now. It carries
   `evidence_class`, `EVIDENCE_BINDING`, `record_digest`, the governance constants and the
   cleanup proof. Only a ratified issuance design may turn such a record into anything more
   — this candidate does not.
6. **Labelling.** Every A2 verdict carries `historical provenance: UNRESOLVED` and
   `marker provenance: UNRESOLVED`, and asserts only present-day facts. Missing, tampered,
   conflicting or unbound evidence ⇒ `PRODUCER_COMPATIBILITY_UNPROVEN`, stop, return to the
   owner. No version is ever inferred from current pins.
7. **Unchanged operational behaviour.** `python -m term1_ai_worker.verify_local_bundle`
   keeps refusing `producer_compatibility_unproven` with the environment configured, and
   `operator_path_invalid` with it unset, exactly as today.

---

## 8. What this candidate explicitly does NOT do

- Does not execute A2, deserialize any real artifact, or access any owner key/artifact/evidence.
- Does not issue, manufacture, reconstruct or relabel evidence; `evidence_issued=False` and
  `evidence_manufactured=False` by construction; fabricated test material cannot pass the
  preparation gates as genuine.
- Does not open, weaken or reorder the three production refusals, the historical gate, or the
  legacy evidence issuance.
- Does not touch A3/B, the C3 workflow, served APIs, schemas, migrations, persistence or the
  Streamlit plan; no retraining, recalibration, new dataset or alternative model.
- Does not merge, force-push, or modify the frozen unified source branch or the previously
  accepted branch.
- Does not claim native Windows, two-account or continuous-custody evidence it cannot produce
  in this environment, and does not present the two evidence routes as equivalent.
