# TERM1 A2 — original-artifact route: readiness and consolidated decision packet

Status: **PREPARATION ONLY. NOT RATIFIED. NOT EXECUTABLE.**
Candidate commit: recorded in the publication report for this change (see §9).
Applies to: one exact original artifact. Opens nothing.

```
REAL_A2=NOT_RUN
GENUINE_AUTHORITY_PROVISIONING=NOT_AUTHORIZED
A3=NOT_AUTHORIZED
B=NOT_AUTHORIZED
MERGE=HOLD
HISTORICAL_ADMISSION=CLOSED
HISTORICAL_PROVENANCE=UNRESOLVED
MARKER_PROVENANCE=UNRESOLVED
HISTORICAL_PRODUCER_VERSIONS=UNPROVEN
HISTORICAL_REPRODUCIBILITY=UNPROVEN
LEGACY_EVIDENCE_ISSUANCE=CLOSED
CLINICAL_USE_AUTHORIZED=False
SERVING_ELIGIBILITY=RESEARCH_ONLY
```

This document is a **decision packet**, not an authorization. Section 2 is the only
place any wording is proposed, and every proposal there is marked as requiring a
signature this repository cannot produce or verify.

---

## 1. What V9 accepted, recorded with sanitized evidence only

The owner-local Windows positive path was accepted by Central on the fabricated
campaign:

| Fact | Value |
| --- | --- |
| Fabricated acceptance HEAD | `10d7ca45216aea83255ef381a1deac5b6463965d` |
| Accepted tree | `c3fb4d9edca3d936891e46d918d7147b9329b90d` |
| Owner-local exit code | `0` |
| Runtime manifest match | all `7163` V4 runtime files |
| Interpreter | Python 3.12.9, all five research pins matched |
| Custody | native handle-pinned |
| Siblings | six identities and digests matched |
| Report transport | protected bytes, commitment verified |
| Scientific controls | 15 passed |
| Deserialization | single, single loader invocation |
| Coalitions | all 32 evaluated |
| Fixtures | 4: 2 verified, 2 abstained |
| Discrepancy | `1.1102230246251565e-16` (measured float) |
| LIME | CERTIFIED |
| Repeatability | verified |
| Job processes remaining | 0 |
| Pinned handles remaining | 0 |
| Disposable root | verified removed |
| Envelope | verified, refused for genuine use |
| Historical gate | CLOSED |

Preserved, unmodified, and not re-run: the owner evidence directory
`TERM1-A2-FABRICATED-V8-32ad97ab7058` and the fabricated workspaces. Nothing in this
change touches them, and the positive campaign is deliberately not repeated.

## 2. Reuse map — what this preparation reuses unchanged

The prepared route **composes** accepted components. No component below was copied,
retuned or shadowed; each is imported by name and its own tests still cover it.

| Concern | Accepted component | Reused how |
| --- | --- | --- |
| Byte capture + custody | `a2_seam.capture_and_authenticate` → `windows_bundle_capture.WindowsBundleCapture` | unchanged; native route required, never downgraded |
| Snapshot + identity freeze | `a2_seam.build_trusted_snapshot` | unchanged |
| Manifest HMAC + marker + six siblings | `captured_bundle.verify_captured_bytes` | unchanged |
| Quarantine fast path | `conditional_historical.require_quarantine_free` | unchanged |
| Warnings-as-errors scope | `conditional_historical.warnings_strict_scope` | unchanged; raises `InconsistentVersionWarning` |
| Worker identity derivation | `a2_seam_worker.derive_identity_from_bytes` | unchanged |
| Grant verification | `a2_seam_worker.verify_authorization` (Ed25519) | unchanged |
| Reservation / high-water / revocation / burn | `a2_seam_trust.ConsumptionState` | unchanged |
| Protected staging + Job-Object containment | `windows_protected_staging` | unchanged, inclusive of the V6 closure and V7 transport |
| Report transport | `a2_seam_native_runner.read_worker_report_from_session` | unchanged |
| Cleanup measurement | `a2_seam_evidence.measure_cleanup_from_session` | unchanged |
| Authorization record parser | `empirical_authorization.parse_empirical_authorization_record` | unchanged |
| Evidence record parser | `empirical_authorization.parse_empirical_evidence_record` | unchanged |
| Envelope issue/verify | `empirical_authorization.build_evidence_envelope` / `parse_evidence_envelope` | unchanged |
| Runtime pins | `producer_compatibility.CANDIDATE_PINS`, `empirical_compatibility.candidate_runtime` | unchanged |
| Numerical checks | `independent_checks.verify_numerics` | unchanged |
| Fixture battery | `synthetic_verification.verify_fixed_synthetic_fixtures` | unchanged |
| SHAP/LIME projection | `scientific_wire.project_scientific` | unchanged |

New in this preparation: `term1_ai_worker/empirical_candidate.py` (constants, the two
gates, the declared condition set) and one gate call in `a2_seam_worker.run_worker`.

## 3. Absent genuine-route components

Each of these is a real absence, not a stub this repository may fill:

| # | Absent component | Why it cannot be supplied here |
| --- | --- | --- |
| A1 | Genuine execution-authorization authority (Ed25519 private key) | Provisioning is a ratified owner act; `register_genuine_authority` refuses and the registry is empty |
| A2 | Genuine evidence-issuance key | Same; separate role, separate key custody |
| A3 | Genuine review anchor + signed review record | The reviewer must exist and sign; no reviewer may be manufactured |
| A4 | Ratified D1–D9 policy values | `RATIFIED_POLICY` is empty; `ratify_empirical_policy` refuses |
| A5 | Owner's real producer HMAC key | Deliberately never in the repository |
| A6 | **Lane derivation for the empirical route** | See D10 — the worker derives `synthetic_fixture`/`historical_artifact` only |
| A7 | Accepted evaluator step-8 rule for the empirical route | The trusted-eligibility decision procedure is centralized in `ai/diagnostic_scope.py` and is *not* wired to this route |

A6 is the one genuine-route gap this preparation **discovered** rather than assumed. The
worker's own byte-derived lane rule is
`synthetic_fixture if synthetic_only else historical_artifact`. There is no derivation
that yields `contemporary_empirical` from authenticated bytes. Consequence today: a real
(non-synthetic) bundle derives `historical_artifact` and hits the unconditional
historical refusal — correct and safe, but it means the empirical route has **no way in**
until the owner and Central decide how the contemporary basis is established from
authenticated evidence (D10).

## 4. What is enforced today (mechanically)

* `authorize_empirical_execution` refuses with `empirical_policy_not_ratified` for the
  original artifact. The artifact identity is checked *first*, so the refusal cannot leak
  authority information to a caller who asked about a foreign artifact.
* `empirical_lane_gate` refuses with `empirical_policy_not_ratified` /
  `genuine_authority_not_provisioned` even when a complete-looking policy is supplied,
  because the provenance must be genuinely non-test and the authorization verified.
* `worker.run_worker` calls that gate for `contemporary_empirical` before any
  authorization is accepted and before any construction, so a **compromised or patched
  custodian still cannot make the restricted worker deserialize**.
* `assert_fabricated_material_cannot_authorize` refuses fabricated provenance at both
  the custodian and worker boundary.
* The historical lane is unchanged: it refuses unconditionally, before authorization.
* `build_empirical_evidence_record` remains an unconditional refusing stub.

Focused tests: `tests/experiments/test_term1_a2_empirical_candidate.py` — 12 tests,
covering the above plus the identity self-consistency, the compiled panel digest, the
condition set, the absence of any offline interval, and the unchanged governance.

## 5. Consolidated decisions D1–D10

D1–D9 were previously proposed in `TERM1_A1_EMPIRICAL_RATIFICATION_DRAFT.md` and
`TERM1_A2_EMPIRICAL_CANDIDATE_20261202.md`. **None is ratified.** D10 is new in this
preparation. For every row: *Your call* is empty on purpose, and no default is applied.

### D1 — Offline validity interval

| | |
| --- | --- |
| Question | What `not_before`/`expires` interval bounds a genuine grant? |
| Options | (a) single-use session window, hours; (b) one owner working day; (c) fixed 30-day window; (d) per-run, signed at issuance |
| Consequence | Short windows limit blast radius of a leaked grant but force re-signing; long windows weaken revocation's practical meaning |
| Needs | owner + central |
| Blocks | genuine issuance |

**Proposed wording for review (NOT GRANTED):** "A genuine grant is valid for one
owner-local working session, `not_before` and `expires` recorded in the signed grant, not
exceeding 24 hours, and is consumed on first use regardless of outcome."

### D2 — Consumption state custodian and rollback assumption

| | |
| --- | --- |
| Question | Who owns the protected consumption/high-water state, and what is assumed about restore? |
| Options | (a) owner-local file under a protected directory, single operator machine; (b) same, with an independently held off-box digest ledger; (c) no state, single-use enforced only by the grant's own nonce |
| Consequence | (a) is what exists and is honest about `NOT_PROOF_AGAINST_FULL_SYSTEM_RESTORE`; (b) narrows the rollback hole at the cost of a second custody procedure; (c) removes replay protection |
| Needs | owner + central |
| Blocks | genuine issuance |

### D3 — Trust-role separation and key custody

| | |
| --- | --- |
| Question | Ratify the four roles (producer HMAC, execution authorization, evidence issuance, review) with distinct keys and no shared material? |
| Options | (a) ratify as implemented; (b) merge evidence issuance into execution authorization for operational simplicity; (c) allow a shared key with a written justification |
| Consequence | (a) is the design and is enforced by `build_trust_anchors` (identical digests are refused). (b)/(c) couple failure domains and void independent signature semantics |
| Needs | owner + central |
| Blocks | genuine issuance |

### D4 — Revocation source and offline blind spot

| | |
| --- | --- |
| Question | What authorizes a local revocation, and is the offline blind spot accepted? |
| Options | (a) owner edits the protected revocation list, applied atomically, unknown remotely until materialized; (b) additionally require a signed revocation record; (c) no local revocation, expiry only |
| Consequence | (a) matches the code; (b) adds an audit trail but requires a signing act at incident time; (c) makes a leaked unexpired grant unstoppable |
| Needs | owner + central |
| Blocks | genuine issuance |

### D5 — What the grant binds

| | |
| --- | --- |
| Question | Is the grant's binding of ten identity keys + the marker digest + six sibling digests + commit/tree/deployment the accepted binding? |
| Options | (a) accept as implemented; (b) additionally bind the six sibling digests into the signed marker; (c) bind only the manifest digest |
| Consequence | (b) strengthens marker provenance (currently `UNRESOLVED`) but requires a producer-side change; (c) is materially weaker |
| Needs | central |
| Blocks | genuine issuance |

### D6 — Reference comparisons

| | |
| --- | --- |
| Question | Are independently authenticated historical reference outputs available for this artifact? |
| Options | (a) `NOT_AVAILABLE`, recorded as such; (b) `AUTHENTICATED_MATCH` with a bound reference digest |
| Consequence | The schema is symmetric: a `NOT_AVAILABLE` record cannot dodge an expected digest and an `AUTHENTICATED_MATCH` record cannot be waved through without one. Fabricating a reference is prohibited in both cases |
| Needs | owner (availability) + central (binding) |
| Blocks | genuine issuance |

### D7 — Marker provenance

| | |
| --- | --- |
| Question | Is the marker digest being authorized by the signed grant acceptable, given the marker itself is not producer-signed? |
| Options | (a) accept (custody + independent authorization stand in for a producer signature); (b) require a producer-signed marker (producer change) |
| Consequence | (a) leaves `MARKER_PROVENANCE=UNRESOLVED` forever; (b) closes it but cannot be done post hoc for this artifact |
| Needs | central |
| Blocks | genuine issuance |

### D8 — Native-only evidence

| | |
| --- | --- |
| Question | Confirm that genuine evidence may originate only on the owner's Windows host with native custody? |
| Options | (a) confirm; (b) allow off-host evidence with a compensating control |
| Consequence | (a) is enforced today by classification; (b) would require a new classification class and would weaken the custody claim |
| Needs | central |
| Blocks | genuine issuance |

### D9 — Lane separation

| | |
| --- | --- |
| Question | Is the contemporary empirical lane separate from the historical lane, with the historical lane permanently refuse-first? |
| Options | (a) ratify the separation as implemented; (b) allow a single lane with a flag |
| Consequence | (a) keeps the historical gate closed and testable; (b) reintroduces exactly the ambiguity the split removed |
| Needs | central |
| Blocks | genuine issuance |

### D10 — Lane derivation for the empirical route (NEW, discovered in this preparation)

| | |
| --- | --- |
| Question | How does an authenticated artifact become `contemporary_empirical`, when the worker's byte-derived rule can only yield `synthetic_fixture` or `historical_artifact`? |
| Options | (a) derive from a signed, ratified registry entry keyed by manifest digest — the worker consults a digest table carried in the protected spec, not a caller boolean; (b) derive from the grant's lane, with the worker requiring the grant to be genuine before accepting the lane; (c) accept a custodian-supplied lane — **not recommended**: it moves a security decision into the parent process |
| Consequence | (a) keeps the decision in authenticated bytes-plus-registry and is testable with fabricated data; (b) is simpler but lets a compromised custodian influence lane, mitigated only by the genuine-grant requirement; (c) is refused |
| Needs | central |
| Blocks | genuine execution (not merely issuance) |

**This preparation deliberately did not implement any of (a)/(b)/(c).** Implementing one
would be silently ratifying the choice.

## 6. Kill-on-close qualification and cleanup semantics

**Kill-on-close.** `run_process_with_logon` returns the accepted `WorkerExecutionResult`,
which has **no** separate `job_kill_on_close_configured` field: the accepted contract
folds kill-on-close into `job_bound`, defined as
`job_bound_before_resume and job_kill_on_close_configured`. The runner therefore reports:

* `containment.a2.job_kill_on_close_configured = None` — **not measured directly**, absent
  from the accepted type, never invented;
* `containment.kill_on_close_folded_into_job_bound = True` — the honest statement that the
  clause is a conjunct of `job_bound`, which *was* observed true.

A directly measured kill-on-close observation is therefore a **native negative control
still required** before genuine issuance (§7, N3).

**Measured cleanup vs structural claims.** Two different kinds of statement, now labelled
separately in the emitted cleanup block:

| Kind | Fields | What it means |
| --- | --- | --- |
| Measured | `files_written`, `persistent_files_remaining`, `processes_left`, `buffers_released`, `worker_exit_code_zero` | observed from the session's own records or the launch result |
| Structural | `database_opened` (`database_basis = STRUCTURAL_NO_DATABASE_IMPORT`) | this code path imports no database module; it says **nothing** about a database having been observed untouched |

`measure_cleanup_from_session` now also emits `measured_observations` and
`structural_claims` so a consumer cannot silently promote the structural claim to a
measurement. No synthetic PASS default exists in either category.

## 7. Native negative controls still required

These must run on the owner's qualified host before any genuine evidence is issued. Each
is a *measurement*, not a review item.

| # | Control | Expected |
| --- | --- | --- |
| N1 | Tampered manifest byte, HMAC unchanged | refuse `snapshot_capture_unauthenticated` |
| N2 | Substituted sibling (same size, different bytes) | refuse `sibling_mismatch` before any load |
| N3 | Directly measured Job-Object kill-on-close | observed true (closes §6's folded clause) |
| N4 | Quarantine sentinel planted in the stage | refuse, sentinel fast path |
| N5 | Second load attempt in the same worker | refuse `two_deserializations` |
| N6 | Unexpected warning during load | refuse (warnings are errors) |
| N7 | Genuine grant replayed after consumption | refuse `authorization_already_consumed` |
| N8 | Genuine grant revoked between reserve and issuance | refuse `authorization_revoked` |
| N9 | High-water regression in the consumption state | refuse `high_water_regressed` |
| N10 | Fabricated evidence envelope presented as genuine | refuse `evidence_not_issuable_as_genuine` |
| N11 | Off-pin interpreter | refuse `evidence_runtime_not_pinned`, no evidence |
| N12 | Non-native custody | refuse `evidence_custody_not_native`, no evidence |
| N13 | Cleanup with a surviving job process | refuse `cleanup_unverified` |
| N14 | Structural claim asserted as measured | refuse (labelled, not promoted) |

N1/N2/N4/N5/N6/N10/N11/N12/N13 already have portable equivalents in the V6/V7 suites;
N3, N7, N8, N9, N14 must be observed natively.

## 8. Owner-local operator prerequisites (in order)

Nothing below is authorized by this document. Each step is a separate decision.

1. **Ratify D1–D10.** No step below is possible until D10 has an answer, because without
   it the empirical lane cannot be derived.
2. **Review this commit** at the exact HEAD/tree published in §9 and accept or reject
   `empirical_candidate.py` and the one wired gate call.
3. **Provision authorities offline**, operator-witnessed, under protected directories:
   execution authorization (Ed25519), evidence issuance, review anchor. None may be the
   producer key. `register_genuine_authority` must be replaced by a ratified provisioning
   procedure — it currently refuses by design.
4. **Name the reviewer** and record their procedure (D3), including how the review digest
   is produced and bound (D6).
5. **Record the ratified policy** into `RATIFIED_POLICY` through the ratified change, with
   the exact values decided in D1–D9, including `reference_status` (D6).
6. **Run the native negative controls** in §7 on the qualified V4 runtime.
7. **Only then** issue a genuine grant and run the original artifact.

Steps 3–7 must happen on the owner's host. None may happen in Arena. The authorized
runtime is the already-qualified
`E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe`; no environment rebuild,
installation, account change or ACL change is requested or permitted.

**Explicitly prohibited in this preparation:** accessing the owner's original artifact,
accessing or copying signing keys, performing a genuine model load in Arena, rebuilding
the Windows environment, manufacturing a review signature, or relabelling the artifact
synthetic.

## 9. Publication

Bounded preparation commit published on `arena/b7a7d9ec-cardioassist-ai`; exact HEAD,
tree, parent, changed paths and test results are in the accompanying report. No merge.

`REAL_A2=NOT_RUN` · `GENUINE_AUTHORITY_PROVISIONING=NOT_AUTHORIZED` ·
`A3=NOT_AUTHORIZED` · `B=NOT_AUTHORIZED` · `MERGE=HOLD`
