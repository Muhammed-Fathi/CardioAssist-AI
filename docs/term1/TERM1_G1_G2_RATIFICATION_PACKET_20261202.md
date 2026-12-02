# G1/G2 Ratification Packet — Contemporary Admission (owner decision block) — v2 after CA-R5

- **Date:** 2026-12-02 · **Branch:** `arena/86a17d3f-cardioassist-ai` · Supersedes the packet of the same date for decision purposes.
- **Design of record under review:** `docs/term1/TERM1_A1_2_R2_CONTEMPORARY_ADMISSION_DESIGN.md` after CA-R5 (`b63f910`).
- **This packet asks; it does not grant.** Nothing below is authorized by this document. Publication authorizes review only. Do NOT infer G1 from this packet, from the acceptance records, or from any test count.
- **Governance right now:** A1_1=ACCEPTED_SYNTHETIC_NATIVE · A1_2_NATIVE_SYNTHETIC=ACCEPTED · A1_3=ACCEPTED_NATIVE_SYNTHETIC_INTEGRATION · A1_4_DORMANT_SCAFFOLD=ACCEPTED_NATIVE_DISPOSABLE · A14_R2_01=ACCEPTED_CLOSED · A1_4_TRANSACTION_ENGINEERING=SYNTHETIC_CORRECTED_PENDING_REVIEW (bounded synthetic evidence; NOT production) · CONTEMPORARY_ADMISSION=DESIGN_COMMISSIONED · G1=NOT_RATIFIED · G2=NOT_AUTHORIZED.

## A. What is on the table

### A.1 G1 — ratify the design of record (design-only act)
"I ratify `docs/term1/TERM1_A1_2_R2_CONTEMPORARY_ADMISSION_DESIGN.md` as the design of record (design only), including the CA-R2, CA-R3, CA-R4 and CA-R5 corrections (execution-derived witness-head record; deterministic six-input projection; witness role model; sequence/floor epoch separation; success-only signed evidence; authorization-vs-evidence ordering; witnessed review provenance; completion-entry ordering and closed witness schema; current-state issuance evaluation; empirical v1 issuer closed)."

G1 ⇒ review path may proceed to a G2 implementation PR. G1 implies NONE of: A1 acceptance, A2/A3/B authorization, implementation/execution/issuance/operationalization, clinical claim, merge.

### A.2 G2 — disabled-candidate implementation with fabricated artifacts and test keys ONLY
"I authorize a separately reviewed implementation PR limited to the seams below, exercised only on fabricated synthetic artifacts with ephemeral test keys (generated, used and destroyed inside the harness; never provisioned keys). Historical issuance stays closed; operational admission remains unreachable absent an explicit owner grant naming the three production refusals."

## B. Minimal new-module inventory G2 would touch (only after G1)

1. `app/term1_contemporary/authorization_schema.py` — closed v1 authorization schema (strict parse; canonical re-encode equality).
2. `app/term1_contemporary/evidence_schema.py` — closed v1 EVIDENCE schema; success-only constants; limitations 7-tuple pinned to `LIMITATIONS`; byte-equality against the reconstructed record (CA-R4-01 mapping).
3. `app/term1_contemporary/witness_book.py` — high-water book; THREE closed entry variants (common/execution-completion/review-acceptance) with per-variant domain-separated canonical digests; single `entry_sequence` field name; S0–S7 fail-closed recovery; fork/rollback refusals.
4. `app/term1_contemporary/execution_record.py` — `term1.contemporary-admission-execution-record/v1` assembly/parse; ordered-event rules; committed provenance constants; head binding.
5. `app/term1_contemporary/projection.py` — CA-R4-01 deterministic six-input projection; byte-equality refusals.
6. `app/term1_contemporary/review_acceptance.py` — witnessed review-acceptance pinning (CA-R5-01): canonical digest recompute of the CE review record; current-book lookup; scope-bound binding (`pre_execution_design|post_execution_evidence`); refuses substituted/self-created/wrongly scoped records.
7. Test-only `tests/backend/term1_contemporary/` — fabricated artifacts + test keys; strict-parse positives/negatives (CA-ADM-03); witness fork/rollback/matrix; crash-boundary propagation; retained-vs-destroyed custody checks. Worker/backend operational seams remain DISABLED, unwired.

**Reuse, do not rebuild:** canonical-encoding/strict-parse idioms (`empirical_authorization.py`); envelope domain separation; fixture-inventory constants (`term1_ai_worker/conditional_historical.py`); the A1.3-style isolated IPC harness; the synthetic transaction-harness discipline (`synthetic_publication_harness.py`); A1.4 dormant-verifier discipline. The three historical production refusals in `verify_local_bundle.py` stay untouched. Full-ML-runtime protected-custody remains a separate unratified CA-ADR (not in G2).

## C. Native Windows requirements for any G1/G2-adjacent verification

Same discipline as the A1 lab procedures: disposable checkout `E:\CardioAssist-A1-Windows-4d1b7a8`; combined test-only venv with `pip check` PASS (inventory SHA-256 recorded; test-only); fresh pytest base strictly within OS temp; ACL helper never weakened; JUnit XML retained verbatim (failures preserved); Linux never substitutes for native; the Procedure-14 selection (90 passed, A14_R2_01=ACCEPTED_CLOSED) is NOT to be re-run without a concrete affected-source reason.

**Proposed focused native selection for TX-R1 (new work since Procedure 14):**
- Module: `tests/backend/term1_c2/test_a1_4_synthetic_publication.py` — expected count = the observed Linux value **97** (re-observe natively; record observed counts verbatim; never weaken or inflate). Threading/contention tests are SQLite-locking-behavior sensitive on Windows process scheduling — a mismatch is a recorded finding, never an acceptance.
- Context: run on the same combined test-only venv; fresh evidence dir `E:\CardioAssist-A1-R2-Lab\a14sync-tx-r1-<tag>` with JUnit SHA-256 recorded; the dormant-scaffold, A1.3 and migration suites serve as unchanged corroboration only if affected-source reasons arise (none today).
- Documentation-only changes (design, packet) trigger NO rerun.

## D. FINAL A1 IMPLEMENTATION ENTRY MAP (what actually remains)

| Stage | State | Entry requirement |
|---|---|---|
| Accepted dormant scaffold (`20261201_09` + verifier) | **ACCEPTED_NATIVE_DISPOSABLE; A14_R2_01=ACCEPTED_CLOSED** | None — do not modify; migrated DB keeps `tr_result_insert_forbidden` |
| Synthetic transaction evidence (A1.4 CE §6 + TX-R1) | **Bounded synthetic corroboration; NOT production implementation** | Review of this packet; no production dependencies |
| Pending production publication integration | **BLOCKED / NOT AUTHORIZED** | Separate owner decision + reviewed A3-class migration REPLACING the forbidden insert path — explicitly not granted now; today no such path exists anywhere |
| Disabled contemporary G2 candidate | **NOT AUTHORIZED until G1 ratified + G2 granted** | Test keys, fabricated artifacts, review PR |
| Full-ML-runtime protected custody seam | **UNRATIFIED design (CA-ADR)** | Separate design review |
| Final A1.5 regression (native, after any production-scoped change) | **NOT RUNNABLE YET** (nothing production exists) | Would follow any future authorized integration |
| Later owner-local A2 execution | **A2 = NOT_RUN** | After G1+; with witness; separate authorization |
| A3 / B authorization | **NOT AUTHORIZED** | Separate decisions; nothing herein grants them |
| A1.5 implementation delta (binding real scientific result envelope, key authorities, consent/assignment reauthorization against real stores, real locking semantics, custody integration, native A1.3/A1.4 re-runs after ANY production-scoped change) | **NOT AUTHORIZED** | A3-class owner decision |

**The synthetic harness is explicitly NOT production implementation.** No migration, trigger swap or publication path is authorized or implied anywhere in this delivery.

## E. CONSOLIDATED OWNER DECISION BLOCK (single block; nothing defaults; silence = not approved)

1. **G1 (ratify design incl. CA-R2/R3/R4/R5):** ☐ Yes ☐ No ☐ Amended (named)
2. **G2 (disabled-candidate implementation; fabricated artifacts; test keys only):** ☐ Yes ☐ No (not now)
3. **G3 (real provisioning authorization):** ☐ Yes ☐ No (not now)
4. **G4-pre (witnessed read-only pinning sitting, in principle):** ☐ Yes ☐ No ☐ Amended
5. **G4 (execution grant):** not grantable yet — noted, not authorized.
6. **G5 (evidence review):** not grantable yet — after an executed attempt; review acceptance sitting required before G6.
7. **G6 (issuance; separate issuance authorization + current-state evaluation required):** not grantable yet — noted, not authorized.
8. **CA-ADM-01 (verification-document status header):** ☐ Approve ☐ Amend ☐ Reject
9. **CA-ADM-02 (mandatory UNRESOLVED clause):** ☐ Approve ☐ Amend ☐ Reject
10. **CA-ADM-03 (issuance-seam reachability; parsers testable at G2; issuance/admission unreachable; G6-class ratification each):** ☐ Approve ☐ Amend ☐ Reject
11. **CA-ADM-04 (no parallel verification architecture; §3.1 narrow seams only):** ☐ Approve ☐ Amend ☐ Reject
12. **CA-ADM-05 (production-gate freeze reaffirmed until explicit owner grant names the three refusals):** ☐ Approve ☐ Amend ☐ Reject
13. **CA-R4-02 success-only simplification (all failed attempts remain unsigned terminal records; no signed refusal variant):** ☐ Confirm ☐ No (name the refusal-variant requirements for a separate review)
14. **CA-R4-03 sequence/floor separation + per-field binding table (§9.8):** ☐ Confirm ☐ Amend ☐ No
15. **CA-R5-01 review provenance (witnessed review-acceptance sittings; physical countersignature; no machine-only authenticity):** ☐ Confirm ☐ Amend ☐ No
16. **CA-R5-02 completion ordering + closed witness-entry variants + single `entry_sequence` field name + retained-vs-destroyed custody split:** ☐ Confirm ☐ Amend ☐ No
17. **CA-R5-03 current state at issuance (E_s/E_c/E_now; separate issuance authorization window; G6 refusal set; preservation ≠ authority):** ☐ Confirm ☐ Amend ☐ No
18. **A1.4 dormant scaffold acceptance confirmed:** `A1_4_DORMANT_SCAFFOLD=ACCEPTED_NATIVE_DISPOSABLE`, `A14_R2_01=ACCEPTED_CLOSED` — acknowledged; no further changes authorized ☐
19. **Explicit non-grant reaffirmation:** "Nothing in this block authorizes historical artifact access, historical deserialization, private-key provisioning outside the G3 item, A2, A3, B, migration, persistence, patient-visible display, clinical claim or merge. `HISTORICAL_ADMISSION=CLOSED` stands in every environment. The historical D-047 identity validator is unaffected; no sealed artifact behavior changes; the three production refusals remain untouched."

*The owner may take any item independently. Central Engineering records silence as non-approval; no item executed, provisioned, witnessed or minted as a consequence of this document.*

## F. Remaining implementation blockers (before anything production)

1. G1 absent ⇒ no G2 PR; G2 absent ⇒ no implementation; G3 absent ⇒ no keys; G4(-pre) absent ⇒ no execution; G5+acceptance sitting absent ⇒ no G6; A3-class absent ⇒ no production path.
2. Owner/production DB in-place barriers (`tr_result_insert_forbidden`) stay; no migration authorized.
3. Native re-corroboration of the publication suite (TX-R1) not yet run on Windows.
4. Full-ML-runtime protected-custody design unratified.
5. Contemporary §3.1 seams unbuilt; every contemporary path disabled by construction.

## G. Standing exclusions (restated)

No historical artifact access · no historical deserialization · no real keys · no retraining · no G3+ · no migration · no activation · no publication · no clinical claim · no merge · Arena 2 parked at `625ef92c85b580bef4a62014e03c5337fbfb7ef7`.
