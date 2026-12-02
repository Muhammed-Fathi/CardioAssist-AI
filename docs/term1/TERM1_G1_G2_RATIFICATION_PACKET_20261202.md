# G1/G2 Ratification Packet — Contemporary Admission (for owner review)

- **Date:** 2026-12-02 · **Branch:** `arena/86a17d3f-cardioassist-ai` · **Design of record under review:** `docs/term1/TERM1_A1_2_R2_CONTEMPORARY_ADMISSION_DESIGN.md` (after CA-R3 `d842b04` and CA-R4 `a520c3d`).
- **This packet asks; it does not grant.** Nothing below is authorized by this document. Publication of this packet authorizes review only.
- **Do not infer G1 ratification or A1 acceptance from anything here.** G1 = NOT_RATIFIED · G2 = NOT_AUTHORIZED today.

## A. What is on the table

### A.1 G1 — ratify the design (design-only act)
"I ratify `docs/term1/TERM1_A1_2_R2_CONTEMPORARY_ADMISSION_DESIGN.md` at `<HEAD after this packet>` as the design of record, including the CA-R2/CA-R3/CA-R4 corrections."

Ratifying G1 means: the design may proceed to a **G2 implementation PR review cycle**. It implies NONE of the following: A1 acceptance, A2/A3/B authorization, implementation authorization, provisioning, execution, issuance, operationalization, clinical claim, merge. Signed contemporary evidence in the design's bounded prototype is **SUCCESS-ONLY** (CA-R4-02); all failed attempts remain unsigned terminal records.

### A.2 G2 — disabled-candidate implementation with fabricated artifacts and test keys only
"I authorize a separately reviewed implementation PR limited to the §3.1 seams and fabricated-artifact verification with test keys only (no real key material)."

G2 would let a builder write ≤ ~200 lines of reviewable code and fabricated-artifact tests. G2 is **not** provisioning, **not** issuance, and opens **no** production seam. Historical issuance stays closed permanently (`historical_evidence_issuance_closed`); operational admission stays unreachable until the owner separately names the three production refusals (A1.4-class + CA-ADM-05).

## B. Minimal new-module inventory G2 would touch (proposal; requires G1 first)

All strict-parse, no runtime import by the application, tests against fabricated artifacts:

1. `app/term1_contemporary/authorization_schema.py` — closed schema for `term1.contemporary-admission-authorization/v1` (strict parse; canonical re-encode equality; 64-hex/UUIDv4 validation).
2. `app/term1_contemporary/evidence_schema.py` — closed schema for `term1.contemporary-admission-evidence/v1` (success-only variant constants: decision, limitations 7-tuple, fixtures by canonical byte-equality vs the execution-derived record — reused from CA-R4-01 mapping; no independent constants).
3. `app/term1_contemporary/witness_book.py` — physical high-water book read/advance + §9.8 sequence/floor separation; local state file; S0–S7 recovery states; fork/rollback refusals (`witness_behind_ledger`, `high_water_rollback_detected`, `revocation_epoch_stale`).
4. `app/term1_contemporary/execution_record.py` — `term1.contemporary-admission-execution-record/v1` assembly/parse; ordered-event rules; mandatory attempted cleanup then terminal REFUSED complete; committed provenance constants (`UNRESOLVED` / `HISTORICAL_UNRESOLVED`); digest → head binding.
5. `app/term1_contemporary/projection.py` — the CA-R4-01 deterministic six-input projection (authorization envelope; execution-derived record; transcript; `E_s`; `E_c`; post-execution G5 review record REQUIRED and `VERIFIED-REVIEWED`) → exact evidence mapping with byte-equality refusals.
6. Test-only: `tests/backend/term1_contemporary/` — fabricated keys/artifacts only; strict-parse positives and adversarial negatives per CA-ADM-03; witness fork/rollback/matrix tests; crash-boundary tests mirroring the synthetic suites; strict runtime-cleanup/custody integration seams stay **disabled candidates** (not wired, no operational import).

**Reuse, do not rebuild:** canonical-encoding/strict-parse idioms from `empirical_authorization.py`; envelope domain separation pattern; `term1_ai_worker/conditional_historical.py` fixture-inventory constants; the synthetic harness pattern (`synthetic_publication_harness.py`) for transaction-boundary tests; `database.py` dormant-scaffold verifier discipline for any future reviewed migration gate. The three historical production refusals in `verify_local_bundle.py` stay untouched.

## C. Native Windows requirements for any G2/G1-adjacent verification (proposal)

1. Fresh disposable checkout root under the owner's controlled lab root (e.g., `E:\CardioAssist-A1-Windows-<tag>`), exact HEAD/tree recorded.
2. Combined test-only venv (ML + backend + OCR pins) with `pip check` PASS; inventory SHA-256 recorded; **test-only**, never a production worker env.
3. Fresh pytest base strictly within the OS temp boundary; never the user profile dir; the Windows ACL helper is never weakened; a failed run's JUnit XML is recorded verbatim and retained.
4. JUnit XML and evidence dirs under the lab root with recorded SHA-256s; raw XML stays owner-side for CE re-inspection on request; Linux evidence is never substituted for native evidence and vice versa.
5. Disposable fabricated DBs only; the owner/production DB is never migrated or inspected by any contemporary path.
6. Physical witness ceremony (G3/G4-class) requires the qualified human witness physically present; ChatGPT/CE review never substitutes; no unattended authorization anywhere.

## D. Remaining A1.4 / A1.5 implementation delta (before ANY A3-class authorization)

A1.4: (i) CE/native review of A14-R2-01 (exact DDL gate) — Linux delivered; native re-corroboration pending owner run; (ii) explicit-removal recovery protocol unchanged (predecessor == `20261128_08` + partial-object inventory + zero scaffold rows + zero grants/epoch movement); (iii) **activation remains dormant** — no production trigger swap, ever, without separate A3-class authorization.

A1.5: production seam candidates (NOT authorized): production DB publication path (would require a reviewed `20261201_09`-class migration replacing `tr_result_insert_forbidden`, which is exactly what remains forbidden); real-key authority binding; full-ML protected-custody integration (Job Objects / handle discipline); wiring the synthetic transaction matrix onto the real schema; consent/assignment reauthorization against real stores with real locking semantics; independent native Windows A1.3/A1.4 re-runs after ANY production-scoped change.

## E. Explicit non-grants reaffirmed

No historical artifact access; no historical deserialization; no real key provisioning; no retraining; no G3+; no production migration; no operational activation; no production publication; no clinical claim; no merge; no schema/admission/A2/A3/B authorization; Arena 2 parked at `625ef92c85b580bef4a62014e03c5337fbfb7ef7`. `HISTORICAL_ADMISSION=CLOSED` in every environment.

## F. To approve G1/G2, the owner signs using the consolidated block

See §17 of the design for the numbered consolidated ratification proposal (G1…G6, CA-ADM-01…05, CA-R4-02/03 confirmations, explicit non-grant reaffirmation). §15 lists the open questions. Both carry no defaults: silence = not approved.
