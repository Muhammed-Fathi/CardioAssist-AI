# Term 1 A1.2 — Conditional owner-local historical bundle verification architecture

- **Status:** `A1_2=PARTIAL_CORRECTION_REQUIRED` — A1.2-R1 mandatory corrections A12-F01…F07 implemented for independent review; **not accepted**
- **Date:** 2026-12-01 (UTC) · A1.2-R1 revision of the original `42a3751`/`0ccb422` publication
- **Branch:** `arena/86a17d3f-cardioassist-ai` (base HEAD for A1.2 work: `cfc4a0b1c74a8aaf98187e6617879cb2d230dfba`, tree `51322b15c4f9a092246c2425ec83fb8249baaeb8`)
- **Stage:** A1.2 (A1.2-R1 corrections) of the Candidate-A execution checkpoint (A1 authorized; A2/A3/B not)
- **Independent review outcome:** Central Engineering rejected acceptance of the original A1.2 delivery (32 tests / 1383 passes acknowledged but "do not establish an integrated, byte-bound loading/evidence boundary"). A1.1-R2 native synthetic acceptance remains accepted; A1.2 remains incomplete pending R1 review.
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

## 2. Implementation — modules added (all synthetic-tested, none connected to admission)

| Module | Role |
|---|---|
| `term1_ai_worker/strict_json.py` | Shared strict primitives: bounded UTF-8 JSON object decoding with duplicate-key and nonfinite rejection; canonical serialization for HMAC domains; exact closed-key/type/format validators (RFC 3339 UTC `Z`, UUIDv4, 64-hex, 40-hex, bundle-name, printable-ASCII bounds, path-like string rejection). |
| `term1_ai_worker/producer_compatibility.py` | PROPOSED strict parser for `term1.producer-compatibility/v1` (the producer-evidence amendment route). Bounded (≤65,536 B), closed top-level keys, duplicate-free, no nulls/nonfinite, exact six `producer_versions`, identity binding against caller-supplied literals, `hmac-sha256-local-compatibility-record-v1` attestation over domain `b'cardioassist.term1.producer-compatibility/v1\x00'` (single NUL byte, 0x00, terminator as committed) + canonical JSON; key ID is the full lowercase SHA-256 of the key (as the proposal text states). Enforces the exact candidate pins (`producer_version_mismatch`). |
| `term1_ai_worker/empirical_authorization.py` | PROPOSED strict interfaces for the empirical route: (a) `term1.a2.empirical-authorization/v1` — the machine-checkable binding record implied by the ratification draft's grant wording (exact 40-hex reviewed commit/tree, UUIDv4 authorization/deployment IDs, owner/reviewer IDs, RFC 3339 UTC validity window with not-yet-valid/expired refusal, the ten artifact identity literals, exact six sibling digests, exact candidate pins, `evidence_schema_version` pin, attestation `hmac-sha256-local-empirical-authorization-v1` over domain `b'cardioassist.term1.a2.empirical-authorization/v1\x00'`, key ID = SHA-256[:16] mirroring the bundle-producer convention). **R1 (A12-F05):** the parser now additionally binds the record to independently established expected `deployment_id`/`owner_id`/`reviewer_id` boundary arguments (caller-supplied key + caller record is never authorization; the expected boundary must come from the trusted local boundary, never from the record). (b) `term1.a2.empirical-evidence/v1` — the closed sanitized evidence record exactly as proposed in the ratification draft (all twelve control booleans exactly `true`, `reference_status` enum with conditional digest presence, fixed `UNPROVEN`/`NOT_ASSESSED`/`NONE` historical literals, `verdict`=`PASS`). **R1 (A12-F04/F05):** records can be constructed only from `AuthenticatedExecution` (execution-derived `ExecutionControls`) via `build_empirical_evidence_record` — a dictionary of booleans is refused; a proposed signed **evidence envelope** (`term1.a2.empirical-evidence-envelope/v1`, domain `b'cardioassist.term1.a2.empirical-evidence/v1\x00'` — single NUL terminator, scheme `hmac-sha256-local-a2-evidence-envelope-v1`, key ID = SHA-256[:16]) binds commit/tree, deployment, authorization identity, six sibling digests, review-record digest and optional reference evidence; `parse_evidence_envelope` admits only against independently established expected values. Synthetic executions contain false controls and can never mint this record. No paths, keys, rows or raw outputs can enter; canonical output contains no backslash, drive letter or `..`. |
| `term1_ai_worker/conditional_historical.py` | The conditional orchestrator. **R1 (A12-F01/F02/F03/F04):** ordered fail-closed stages — provenance/route validation → quarantine fast path (`quarantine_sentinel_present`) → profile derived from the authenticated byte set (never from the caller's provenance string) → byte-only capture verification (wraps `verify_captured_bytes`; synthetic development packages: pin + manifest HMAC + six-sibling sizes/digests + bounded duplicate-free sibling JSON) → optional byte-stable source↔stage handoff → **complete authenticated manifest model/protocol/profile/panel identity verified BEFORE any loader** (`manifest_identity_mismatch`) → evidence route (producer: not-ratified refusal / parse + candidate pins; empirical: missing-authorization refusal / parse + deployment/owner/reviewer boundary + **six ACTUAL captured digests bound to the authenticated authorization** (`sibling_digest_mismatch`)) → exact runtime pins → **historical artifacts refuse with `historical_loading_not_ratified` before any deserialization** → authenticated synthetic-only eligibility enforced before any synthetic load (manifest `eligibility.synthetic_only is True` AND `research_authorization is None` AND unaccepted development package; a caller-supplied provenance string is never sufficient) → the ONLY deserialization path consumes the exact captured immutable bytes through the reviewed seam `ResearchCadPredictor.from_verified_synthetic_bytes` (`io.BytesIO`; never a reopened path; the caller-supplied `predictor_loader` is REMOVED) under a warnings-as-errors scope that covers the real load (warnings-promoted-to-errors propagate with identity) → fixed fixtures (raw/calibrated numerics, 32-coalition SHAP, LIME policy withholding, repeatability, missingness) → returns an `AuthenticatedExecution` (aggregate verdicts only). Evidence cannot be minted from it while synthetic controls are false. |
| `tests/experiments/test_term1_conditional_historical.py` | **57** synthetic-only tests (A1.2-R1): every stage, refusal code, binding failure, boundary condition, fixed independent HMAC test vectors, genuine fabricated-bundle end-to-end deserialization from authenticated bytes (raw/calibrated + 32-coalition SHAP + LIME + repeatability + missingness), six-digest parametrized mismatch controls, parametrized manifest-identity mismatch controls, eligibility acceptance/refusal controls, envelope round-trip/tamper/boundary controls, evidence-minting impossibility for synthetic executions, warnings-scope-through-real-load regression, no-side-effects import scan (top-level forbidden roots incl. `ai`; lazy function-level `ai` imports permitted per A12-F02 seam reuse). The preconstructed-predictor pattern was REMOVED; no test labels itself custody evidence. |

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
| Sanitized, bounded evidence output | Closed `term1.a2.empirical-evidence/v1` record; constructible ONLY from `AuthenticatedExecution` (execution-derived controls); round-trip-validated; cannot carry paths, keys, rows or raw outputs; ≤16,384 B; six-sibling digests only; fixed historical literals. **R1: synthetic executions can never mint it; a proposed signed evidence envelope binds commit/tree, deployment, authorization identity, six sibling digests, review-record digest and optional reference evidence** | IMPLEMENTED (synthetic-tested); envelope PROPOSED |
| Zero runtime database writes or inference publication | New modules import no backend module, `sqlite3`, network, subprocess or pickle roots at ANY level; module-level import roots additionally forbid `ai` (lazy function-level `ai` imports permitted solely to reuse the reviewed synthetic seam, A12-F02); no `inference_result` access; outputs are aggregate verdicts only | IMPLEMENTED (AST-scanned) |

## 4. Test evidence (Linux sandbox; Python 3.11.2 venv `/tmp/venv-ai-worker`, pins present)

- New suite: **57 passed, 0 failed** (`tests/experiments/test_term1_conditional_historical.py`)
- Full `tests/experiments` preservation suite after the change: **1408 passed, 15 skipped, 0 failed**, 486.95 s (skips are the pre-accepted platform/conditional skips, e.g. POSIX-only and native-Windows-only paths)
- `pip check`: **No broken requirements found.**
- Linux-sandbox results are a separate evidence class from native Windows results; this document makes no native-Windows claim for A1.2 code. Note: the Linux Python is 3.11.2, so the exact-candidate-runtime check is exercised via the established monkeypatch pattern; the native Windows candidate (Python 3.12.9) is where the pins bind for real.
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
7. **A1.2 review status** — the original delivery was rejected (A1.2-R1 pending); the R1
   corrections are synthetic-verified on Linux only; independent review and native Windows
   execution are outstanding.
8. **Evidence authenticity** — `term1.a2.empirical-evidence-envelope/v1` is a NEW proposal
   (domain, scheme, key-ID format, max size) introduced by A1.2-R1 for review; it is not text
   from any ratified document and MUST be ratified (or amended) before any use. No operational
   A2 admission parser exists or is authorized until its trust design is independently approved.
   The proposed HMAC trust model is unratified; no external signing infrastructure is assumed
   or invented; key separation between the bundle-producer HMAC key and authorization/evidence
   keys is structurally enforced (`evidence_key_not_independent`), but the key lifecycle itself
   is an owner/reviewer decision.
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
draft's `term1.a2.empirical-evidence/v1`. Suggested supplemental sentence to append to the grant
to cover the new proposed authorization record:

> "…and the machine-checkable authorization is recorded as `term1.a2.empirical-authorization/v1`
> with the exact reviewed 40-hex commit and tree, deployment, validity window, owner and reviewer
> identities, the artifact/source/panel and six digest binding, and the six candidate runtime
> pins; any deviation or expiry fails closed."

A pass under this route applies only to the exact artifact and exact tested environment; it does
not prove historical producer versions, historical reproducibility, clinical validity, A3, B or
any activation. Stop on any missing prerequisite, ambiguity or failure.

### 6.3 Independent review requests

- review the R1 implementation commit/tree recorded in the A1.2-R1 publication message;
- confirm the expected-boundary argument binding (deployment/owner/reviewer) is the correct
  shape of "independently established", or direct amendments;
- confirm the six-digest binding, manifest-identity-before-load ordering, and the
  synthetic-only-eligibility enforcement (manifest-authenticated, not caller-string) are sound;
- confirm reuse of `from_verified_synthetic_bytes` as the only deserialization seam is acceptable,
  and that removal of the caller-supplied `predictor_loader` is correct;
- confirm the warnings-promoted-to-errors propagation contract (warnings keep identity) is sound;
- confirm the proposed evidence-envelope scheme (`term1.a2.empirical-evidence-envelope/v1`),
  its domain/key-ID format, or direct amendments — and that no A2 admission parser may be built
  before that trust design is approved;
- confirm the closed-key sets, NUL-terminated HMAC domains, key-ID conventions, RFC 3339 bounds
  and the fixed independent test vectors in the suite are acceptable;
- confirm the sanitized evidence output cannot carry paths, keys, rows or raw model outputs;
- confirm `verify_local_bundle.py` remains unmodified.

## 7. Next exact local verification procedure (owner-local, only after review + ratification)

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

- B-A1.2-1: independent review of the A1.2-R1 candidate tree (this implementation) — pending Central Engineering.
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
- B-A1.2-8: contemporaneous-admission alternative for the historical marker (if the owner wants
  one) — a policy CHANGE requiring separate owner ratification; must record "historical
  provenance: UNRESOLVED"; not opened by A1.2-R1.
- B-A1.2-9: evidence-envelope ratification (or amendment) — owner/reviewer decision; no A2
  admission parser is authorized until its trust design is independently approved.
- B-A1.2-7: A3/B remain unauthorized; `tr_result_insert_forbidden` remains armed; no Alembic
  revision reserved (see `docs/term1/TERM1_A1_4_MIGRATION_DEPENDENCY_FORECAST.md`).

## 9. Changed files (this workstream)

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

`A1_1=ACCEPTED_SYNTHETIC_NATIVE` · `A1_2=PARTIAL_CORRECTION_REQUIRED` · `A1=INCOMPLETE` · `A2=NOT_RUN` ·
`A3=NOT_AUTHORIZED` · `B=NOT_AUTHORIZED` · `C3=READINESS_ONLY` · `A3_DDL=NOT_AUTHORIZED` ·
`CLINICAL_DEPLOYMENT=NOT_CLAIMED`. No historical artifact access; no operational deserialization;
no real inference activation; no patient-visible score; no merge.
