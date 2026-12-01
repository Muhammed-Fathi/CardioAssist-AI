# Term 1 A1.2 — Conditional owner-local historical bundle verification architecture

- **Status:** `IMPLEMENTED_SYNTHETIC_VERIFIED_PENDING_INDEPENDENT_REVIEW_AND_OWNER_RATIFICATION`
- **Date:** 2026-12-01 (UTC)
- **Branch:** `arena/86a17d3f-cardioassist-ai` (base HEAD for A1.2 work: `cfc4a0b1c74a8aaf98187e6617879cb2d230dfba`, tree `51322b15c4f9a092246c2425ec83fb8249baaeb8`)
- **Stage:** A1.2 of the Candidate-A execution checkpoint (A1 authorized; A2/A3/B not)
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
| `term1_ai_worker/producer_compatibility.py` | PROPOSED strict parser for `term1.producer-compatibility/v1` (the producer-evidence amendment route). Bounded (≤65,536 B), closed top-level keys, duplicate-free, no nulls/nonfinite, exact six `producer_versions`, identity binding against caller-supplied literals, `hmac-sha256-local-compatibility-record-v1` attestation over domain `b'cardioassist.term1.producer-compatibility/v1\\x00'` (literal backslash-x-0-0 as written in the proposal) + canonical JSON; key ID is the full lowercase SHA-256 of the key (as the proposal text states). Enforces the exact candidate pins (`producer_version_mismatch`). |
| `term1_ai_worker/empirical_authorization.py` | PROPOSED strict interfaces for the empirical route: (a) `term1.a2.empirical-authorization/v1` — the machine-checkable binding record implied by the ratification draft's grant wording (exact 40-hex reviewed commit/tree, UUIDv4 authorization/deployment IDs, owner/reviewer IDs, RFC 3339 UTC validity window with not-yet-valid/expired refusal, the ten artifact identity literals, exact six sibling digests, exact candidate pins, `evidence_schema_version` pin, attestation `hmac-sha256-local-empirical-authorization-v1` over domain `b'cardioassist.term1.a2.empirical-authorization/v1\\x00'`, key ID = SHA-256[:16] mirroring the bundle-producer convention); (b) `term1.a2.empirical-evidence/v1` — the closed sanitized evidence record exactly as proposed in the ratification draft (all twelve control booleans exactly `true`, `reference_status` enum with conditional digest presence, fixed `UNPROVEN`/`NOT_ASSESSED`/`NONE` historical literals, `verdict`=`PASS`), plus a round-trip constructor `build_empirical_evidence_record` that emits records only from aggregate verdicts (no paths, keys, rows or raw outputs can enter; canonical output contains no backslash, drive letter or `..`). |
| `term1_ai_worker/conditional_historical.py` | The conditional orchestrator. Ordered, fail-closed stages: provenance/route validation → explicit quarantine fast path (`quarantine_sentinel_present`, packaging parity) → byte-only authenticated capture verification (identity, HMAC, exact eight-file inventory, six sibling sizes/digests, acceptance marker binding; wraps `captured_bundle.verify_captured_bytes`) → optional byte-stable source↔stage handoff (`verify_stage_handoff`, wraps `staged_integrity.verify_source_and_stage`, no path reopen) → evidence route (`producer` → `producer_compatibility_unproven` / parse + candidate pins; `empirical` → `empirical_authorization_missing` / parse + binding) → exact runtime pins → **historical artifacts refuse with `historical_loading_not_ratified` before any deserialization, in every environment** → synthetic provenance proceeds only through a caller-supplied `predictor_loader` under a warnings-as-errors scope, checks predictor descriptor identity against the captured bytes and fixed fixtures, and returns aggregate verdicts only. |
| `tests/experiments/test_term1_conditional_historical.py` | 32 synthetic-only tests covering every stage, refusal code, binding failure, boundary condition and the no-side-effects import scan. |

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
| Exact historical bundle identity and source binding | `identity_mapping` + capture verification against caller-supplied literals (never defaults, never inferred); execution-checkpoint literals remain the reference values | IMPLEMENTED (synthetic-tested) |
| Original producer HMAC authentication | `captured_bundle.verify_captured_bytes` (`hmac-sha256-local-producer-v1`), re-used | IMPLEMENTED (synthetic-tested) |
| Exact six-sibling inventory, digest and size verification | `captured_bundle.verify_captured_bytes` (`manifest.files` table, size_bytes exact, 64-hex SHA-256); INVENTORY = manifest + marker + six siblings, no extras permitted | IMPLEMENTED (synthetic-tested) |
| Acceptance-marker provenance and quarantine checks | Marker parse + binding (`accepted_for_loading is True`, `bundle_acceptance/v1`, dir-name + source-SHA binding) reused; explicit `require_quarantine_free` fast path with exact refusal code `quarantine_sentinel_present`; marker digest pin only from independently reviewed evidence via `expected_marker_sha256`; historical marker provenance remains `UNRESOLVED` (recorded in the acceptance doc) | IMPLEMENTED (synthetic-tested); historical provenance UNRESOLVED |
| Continuous protected custody and authenticated byte-stable handoff through the actual loading boundary | Custody: reuse of the accepted A1.1-R2 native two-account implementation (unmodified). Handoff: `verify_stage_handoff` (source↔stage exact-byte comparison + marker pin; never reopens a path). The actual deserialization boundary remains byte-stable and closed: historical artifacts stop at `historical_loading_not_ratified`; no pathname-reopen loader exists or was added | IMPLEMENTED (synthetic-tested); historical boundary CLOSED |
| Strict verification of the proposed empirical authorization and evidence schemas | `empirical_authorization.parse_empirical_authorization_record` (`term1.a2.empirical-authorization/v1`, PROPOSED) and `parse_empirical_evidence_record` / `build_empirical_evidence_record` (`term1.a2.empirical-evidence/v1`, as drafted) | IMPLEMENTED (synthetic-tested); NOT RATIFIED |
| Exact runtime pins | `exact_runtime_pins` (exact six-key equality; no inference, no fallback); candidate pins unchanged | IMPLEMENTED (synthetic-tested) |
| Warning rejection established before deserialization | `warnings_strict_scope` (all warnings → errors incl. `InconsistentVersionWarning`) entered before any loader invocation; proven by test that a warning-emitting loader propagates as an exception out of the pipeline | IMPLEMENTED (synthetic-tested) |
| Independent raw/calibrated numerical checks and 32-coalition LinearSHAP oracle | `independent_checks.verify_numerics` via `synthetic_verification.verify_fixed_synthetic_fixtures` (coalitions_evaluated == 32, max_abs_discrepancy, raw + calibrated log-odds) | IMPLEMENTED (reused, covered by suite) |
| Registered LIME quality policy and withholding behavior | `synthetic_verification` (LimeQualityPolicy via `ai.lime_quality`, `lime_weights_trusted` gate; withholding proven when quality not met); `lime_wire.project_lime` for the proposed certified projection | IMPLEMENTED (reused, covered by suite) |
| Repeatability and missingness/refusal verification | `verify_fixed_synthetic_fixtures` (double prediction, explanation repeatability, `ABSTAINED_OPTIONAL_FIELD_MISSING` for optional missing `trestbps`/`restecg`); refusal controls exercised per parser/capture/pins/quarantine/identity/handoff | IMPLEMENTED (reused + new) |
| Sanitized, bounded evidence output | Closed `term1.a2.empirical-evidence/v1` record; `build_empirical_evidence_record` round-trip-validates and cannot carry paths, keys, rows or raw outputs; ≤16,384 B; six-sibling digests only; fixed historical literals | IMPLEMENTED (synthetic-tested) |
| Zero runtime database writes or inference publication | New modules import no backend module, `sqlite3`, `ai`, `joblib`, `pickle`, network or subprocess roots (AST-scanned by test); no `inference_result` access; outputs are aggregate verdicts only | IMPLEMENTED (AST-scanned) |

## 4. Test evidence (Linux sandbox; Python 3.11.2 venv `/tmp/venv-ai-worker`, pins present)

- New suite: **32 passed, 0 failed** (`tests/experiments/test_term1_conditional_historical.py`)
- Full `tests/experiments` preservation suite after the change: **1383 passed, 15 skipped, 0 failed**, 525.94 s (skips are the pre-accepted platform/conditional skips, e.g. POSIX-only and native-Windows-only paths)
- `pip check`: **No broken requirements found.**
- Linux-sandbox results are a separate evidence class from native Windows results; this document makes no native-Windows claim for A1.2 code.
- Native Windows for the A1.2 modules: **NOT_RUN**. The A1.1-R2 acceptance covers only the A1.1-R2 gate (see `TERM1_A1_1_R2_NATIVE_SYNTHETIC_ACCEPTANCE.md`).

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
   the `\\x00`-as-written HMAC domain separators are proposed for review and must be frozen
   verbatim at ratification.
6. **`_producer_evidence`** in `verify_local_bundle.py` remains unconditionally
   `producer_compatibility_unproven` (pinned by test); the authenticated-manifest parser
   (`manifest_evidence.py`) remains unconnected.
7. **A1.2 review status** — implementation is synthetic-verified on Linux only; independent
   review and native Windows execution are outstanding.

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

- review the exact implementation commit/tree recorded in the A1.2 publication message;
- confirm the closed-key sets, HMAC domains, key-ID conventions and `Z`-suffixed RFC 3339 bounds
  are acceptable, or direct amendments;
- confirm the warning-strict-before-deserialization ordering and the historical-gate placement;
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

- B-A1.2-1: independent review of the A1.2 candidate tree (this implementation) — not started in Arena.
- B-A1.2-2: native Windows execution of the A1.2 suite — NOT_RUN.
- B-A1.2-3: ratification (or amendment) of `term1.producer-compatibility/v1` and/or the empirical
  authorization/evidence schemas — owner decision, pending §6 review.
- B-A1.2-4: historical marker provenance — UNRESOLVED; requires independently established original
  custody-chain evidence; out of Arena's reach.
- B-A1.2-5: historical `POST_RUN_ACCEPTANCE.json` remains unsigned; no quarantine event recorded.
- B-A1.2-6: verified byte-stable loading boundary for the historical artifact (post-A1.2) — does
  not exist yet; `verified_byte_loader_not_implemented` stands.
- B-A1.2-7: A3/B remain unauthorized; `tr_result_insert_forbidden` remains armed; no Alembic
  revision reserved (see `docs/term1/TERM1_A1_4_MIGRATION_DEPENDENCY_FORECAST.md`).

## 9. Changed files (this workstream)

New: `term1_ai_worker/strict_json.py`, `term1_ai_worker/producer_compatibility.py`,
`term1_ai_worker/empirical_authorization.py`, `term1_ai_worker/conditional_historical.py`,
`tests/experiments/test_term1_conditional_historical.py`,
`docs/term1/TERM1_A1_1_R2_NATIVE_SYNTHETIC_ACCEPTANCE.md` (A1.1-R2 record),
`docs/term1/TERM1_A1_2_CONDITIONAL_HISTORICAL_BUNDLE_VERIFICATION.md` (this file),
`docs/term1/TERM1_A1_4_MIGRATION_DEPENDENCY_FORECAST.md` (A1.4 forecast).

Modified: `docs/term1/TERM1_A1_1_R2_WINDOWS_PROTECTED_STAGING_RUNBOOK.md` (status header only).

Untouched, intentionally: `term1_ai_worker/verify_local_bundle.py`, `captured_bundle.py`,
`staged_integrity.py`, `verified_bytes.py`, all `windows_*` custody modules, `ai/` tree,
`backend/` tree, all migrations, all historical failure/review documents, `AGENTS.md`.

## 10. Governance snapshot (unchanged)

`A1_1=ACCEPTED_SYNTHETIC_NATIVE` · `A1_2=IN_PROGRESS` · `A1=INCOMPLETE` · `A2=NOT_RUN` ·
`A3=NOT_AUTHORIZED` · `B=NOT_AUTHORIZED` · `C3=READINESS_ONLY` · `A3_DDL=NOT_AUTHORIZED` ·
`CLINICAL_DEPLOYMENT=NOT_CLAIMED`. No historical artifact access; no operational deserialization;
no real inference activation; no patient-visible score; no merge.
