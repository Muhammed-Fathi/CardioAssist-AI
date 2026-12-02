# Term-1 A2 — final corrective gate (C01–C06)

**Status: CANDIDATE for Central Engineering review. NOT operational.**
`HISTORICAL_ADMISSION=CLOSED` · `HISTORICAL_PROVENANCE=UNRESOLVED` ·
`MARKER_PROVENANCE=UNRESOLVED` · `HISTORICAL_PRODUCER_VERSIONS=UNPROVEN` ·
`LEGACY_EVIDENCE_ISSUANCE=CLOSED` · `A2=NOT_RUN` · `A3=B=NOT_AUTHORIZED`.

Parent `8afb032c833ebedcc41812d5cc726f7a523452d3` (tree
`26070b6c4df46a64e683be21a630def69fda14c9`). Owner direction preserved:
`D-A2-2 = OWNER_APPROVED_ENGINEERING_DIRECTION`, `EMPIRICAL_ROUTE = SELECTED`.
No route-selection question is reopened. No key was provisioned, no grant issued,
no real evidence produced, and the owner's bundle was never read.

---

## 1. C01 — authorization consumption and actual concurrency

**The defect was real.** `consume()` performed an unlocked read-modify-write over a
shared temp filename; atomic *replacement* says nothing about the read-modify-write.
`run_connected` then consumed *after* the worker ran, and `consume=False` was a
public bypass.

| Correction | Where |
|---|---|
| `ReservationLock` — exclusive `O_CREAT\|O_EXCL` lock, stale-lock recovery, bounded wait | `a2_seam_trust.py` |
| Every read-modify-write (reserve/commit/burn/revoke) inside the lock | `a2_seam_trust.py` |
| Durable `reserve()` **before** spawn; `commit()` only after the worker proves the grant | `a2_seam_connected.py` |
| `burn()` — a crashed or refused execution spends the grant and never restores it | `a2_seam_trust.py`, `a2_seam_connected.py` |
| `consume=False` bypass removed from the signature entirely | `a2_seam_connected.py` |
| Revocation rechecked at the execution boundary and again at issuance | `a2_seam_connected.py` |
| Strict UTC parser + trusted measured clock; no caller `now_utc` | `a2_seam_trust.trusted_now/parse_utc` |
| Rollback limitation preserved and asserted in a test | `ROLLBACK_TRUST_ASSUMPTIONS` |

**Actual concurrency, not sequential calls.** `test_actual_competing_processes_reserve_at_most_once`
starts **8 spawned processes** synchronized on a `multiprocessing.Barrier` racing to
reserve the same authorization id: exactly **1** reserves, **7** refuse with
`authorization_already_consumed`.

**Proven decisive:** re-running that test against a mutated implementation with the
lock removed (plus a deliberate 50 ms delay inside the critical section) makes it
**fail** — 1 failed. The test detects a non-atomic implementation rather than
passing by luck.

## 2. C02 — genuine evidence classification

**Both defects confirmed and removed.** `IssuanceContext` no longer has
`native_host`/`test_anchors`/`custody` fields at all (asserted by `dataclasses.fields`),
and the classification is no longer appended outside the signature.

* Classification is derived by `classify()` from an `AuthorityProvenance` (configured,
  not caller-declared) plus the **captured** custody class.
* The envelope's `domain`, `evidence_class`, `issuable_as_genuine` and the derivation
  reason live **inside** the signed payload, and the HMAC domain separator is the
  claimed domain — so a relabelled envelope fails signature verification.
* `verify_envelope` dispatches on the **signed** domain and re-derives the genuine bar
  (`windows_custody_verified`, a verified review) instead of trusting a label.
* Genuine issuance is **closed**: `issue_envelope` refuses unless
  `genuine_authority_ratified`, which no caller can set through this candidate.

Tests: label substitution, recomputed-digest relabelling, fabricated-envelope-as-genuine,
and the derived-not-declared matrix all pass.

## 3. C03 — pinned-runtime issuance tests and the accepted parser

The accepted strict parser still requires `windows_custody_verified is True` and all
twelve booleans. **It was not weakened and custody was not falsified.** Instead:

* the **fabricated** path is domain-separated (`term1.a2.fabricated-test-evidence/v1`)
  and records `windows_custody_verified: False` truthfully, so it *cannot* satisfy the
  genuine verifier — a test asserts the accepted parser **rejects** the fabricated
  record;
* issuance **logic** (domain separation, control gating, review binding) is now tested
  on this host with an explicitly synthetic worker report, instead of being skipped;
* `test_complete_connected_path_end_to_end` now states the correct expectation per
  environment: fabricated envelope when pinned, `None` + `OFF_PIN_TECHNICAL_ONLY` when
  not;
* every `ON_PIN` conditional was audited. **One skip remains** — on this host only —
  and it is the genuine end-to-end issuance path, which cannot run off the pinned
  runtime. That is reported as a limitation, not claimed as a pass.

## 4. C04 — independent review and authority binding

`review_anchor` is now **used**. `verify_review_record` verifies an Ed25519 signature
over a canonical review payload and binds reviewer ≠ owner, commit/tree/deployment,
the artifact identity, all six sibling digests, the marker digest and the reviewed
custody class. `review_record_sha256` in the evidence record is **derived from the
verified review**, never from a caller-supplied digest. Genuine issuance requires it.

Tests cover a valid signed review, owner==reviewer, wrong commit/sibling/marker/custody,
an untrusted signing key (`review_trust_anchor_absent`) and an absent anchor. No real
reviewer identity or genuine authority is invented.

## 5. C05 — cleanup and execution evidence

* `measure_cleanup` no longer fabricates: `processes_left` is the observed child state,
  `buffers_released` is inferred from actual exit, and `database_opened` is reported as
  a **structural** guarantee labelled `STRUCTURAL_NO_DATABASE_IMPORT`, with
  `measured` and `structural` key lists in the record.
* `refusal_controls_passed` is a **measured result**: the worker runs a real negative
  control in its own process (a second construction on an exhausted trace must be
  refused) and reports the observation.
* `worker_identity_continuous` comes from the worker's own derivation, not the parent.
* Issuance refuses if any of the 18 controls is missing (`test_any_missing_control_blocks_issuance`).
* Unkeyed hashes are documented as bookkeeping; authenticity comes only from the signed
  envelope.

## 6. C06 — Windows protected worker integration

`term1_ai_worker/a2_seam_native_runner.py` is the consolidated **executable** runner
(not prose). It reuses the accepted stack — `windows_stage_security` (token/ACL/SDDL),
`windows_protected_staging.execute_protected_stage_session` (NTFS/volume verification,
handle pinning, Job-Object containment), `windows_stage_worker_probe` (report
validation) and `WindowsBundleCapture`. It builds the launcher via the accepted
`_build_worker_launcher(domain, username, pw_buf, timeout_seconds)` and zeroes the
credential buffer afterwards.

What runs **inside** the protected worker is the real connected leg: grant
verification, runtime measurement, the single byte-only deserialization and the full
scientific battery. The producer HMAC key never crosses the account boundary — the
spec carries captured bytes, digests and the Ed25519 **public** anchor only (asserted).

Tests assert the runner exists, refuses off Windows with `windows_required` (exit 2),
imports the accepted components, invents no containment of its own, carries no
producer key, and insists on a fabricated fixture.

**Honest limitation:** the session host is Linux, so the staging integration could not
be *executed* here. The runner is complete code with a passing structural test suite;
its native execution is W-1…W-4 on the owner host, and I do not claim otherwise.

## 7. Focused results (observed)

| Suite | Result |
|---|---|
| `test_term1_a2_seam_connected.py -W error` | **62 passed**, 0 skipped |
| connected + single-path + admission candidate | **103 passed** |
| six seam/loader lanes, `-W error` | **265 passed** |
| `tests/backend/test_model_artifact_admission.py` | **177 passed** |
| mutated unlocked `reserve()` | **caught** (1 failed) |

## 8. Remaining native-only checks

1. `python -m term1_ai_worker.a2_seam_native_runner --workspace … --custodian … --worker … --python …` on Windows/Python 3.12.9 with the research pins.
2. Two-account NTFS custody: reparse/hardlink/volume/ACL refusals, `NATIVE_HANDLE_PINNED`
   in the record.
3. Job-Object containment verified from the launcher result
   (`created_suspended`, `job_bound_before_resume`, `descendants_terminated_verified`).
4. The single remaining skip: genuine-domain end-to-end issuance on the pinned runtime.

## 9. Prerequisites for separately authorized real A2 execution

1. Central acceptance of this tree.
2. Owner ratification of D1–D9 as implemented (offline interval, named high-water
   custodian, four-role separation, revocation policy, marker-in-grant binding).
3. A genuine execution authority, evidence-issuance key and review anchor provisioned
   off the artifact, plus a signed review record from a non-owner.
4. `genuine_authority_ratified` enabled only by that ratified provisioning step.
5. A named custodian and backup policy for `consumption_state.json`.
6. Explicit owner authorization to read the original bundle, with its exact pins.
