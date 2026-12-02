# A1.4 — Scenario M′ migration dependency forecast and implementation-entry checklist (DESIGN PREPARATION ONLY; no migration authored; nothing reserved)

- **Status:** `A1_4=DESIGN_PREPARATION_ONLY` · `CONTEMPORARY_ADMISSION=DESIGN_COMMISSIONED` · `A3=NOT_AUTHORIZED` · `C3=READINESS_ONLY`
- **Date:** 2026-12-01 (UTC) · **Branch:** `arena/86a17d3f-cardioassist-ai`
- **Decision of record (Central Engineering):** Candidate **M′** — accepted revision 08 → future dormant A1 activation scaffold → future C3 cutover; ORM metadata parity PREFERRED; Arena 2 parked. This document prepares the implementation design; it authors no DDL, reserves no revision number, changes no schema, and does not imply approval of anything.

## 1. Direction confirmed against the repository

An actual read-only inventory of the accepted baseline at the current HEAD:

| Pin | Location | Value |
|---|---|---|
| Alembic head | `backend/migrations/versions/20261128_08_c2_documents_ocr.py` | `revision = "20261128_08"`, `down_revision = "20261128_07"` |
| Term-1 trigger inventory | `backend/app/term1/triggers.py` `C2_TRIGGER_DEFINITIONS` | 15 triggers (health_profile ×2, snapshot ×2, assessment scope/pointer/no-delete ×3, attempt ×5, result ×3) |
| Document trigger inventory | `20261128_08_c2_documents_ocr.py` `TRIGGER_DEFINITIONS` (re-exported via `term1_c2_documents/triggers.py`) | 14 triggers |
| Result barrier | `tr_result_insert_forbidden` | Present; must remain **byte-exact** until a separately authorized activation swap |
| Activation scaffold | `a3_activation_state` | **Absent** (no such table at revision 08) |
| `tr_result_insert_a3_guard` | — | Absent |
| Disposable migrated DB (design-verification) | `tests/backend/c2/test_a1_4_revision08_invariants.py` | 3 tests PASS on a throwaway `c2_schema`-migrated database (2026-12-01) |

**Revision-08 invariants verified on the disposable database (not on any production store):** `alembic_version == 20261128_08`; all required tables present; zero `a3*`/`*activation*` artifacts in `sqlite_master`; `inference_result` empty; `PRAGMA integrity_check == ok`; `PRAGMA foreign_key_check == []`; all 29 triggers present with byte-exact normalized SQL; `tr_result_insert_forbidden` unchanged.

## 2. Concrete remaining delta (what A1.4 actually is)

Ordered by dependency; every line is design-prep content — no item below is implemented, authorized, or reserved by this document:

1. **ORM metadata ↔ migration parity (PREFERRED strategy).** Reconcile `backend/app/term1/` + `backend/app/term1_c2_documents/` SQLAlchemy models/metadata against the exact revision-08 schema (tables, columns, types, constraints, indexes, server defaults, trigger attachment points). Deliverable: a mechanical parity harness (metadata-vs-`PRAGMA` diff on the disposable migrated fixture) with zero deltas at merge time, plus the policy "ORM must never imply a schema change by itself". Any unavoidable deviation requires a written, reviewed downgrade/rollback story before authoring.
2. **Dormant/active/revoked state invariants.** A singleton `a3_activation_state` (per `TERM1_A1_ACTIVATION_SIGNATURE_PROPOSAL.md`): `DISABLED | ACTIVE | REVOKED`, closed CHECK constraints, consistency checks tying marker presence to state, exact single-row guarantee enforced by the schema. Disabled is the only state reachable at revision 08+N.
3. **Exact trigger inventory after activation (proposed, review-gated):** keep all 29 revision-08 triggers untouched except `tr_result_insert_forbidden` is swapped — atomically, in the same `BEGIN IMMEDIATE` — for the exact reviewed `tr_result_insert_a3_guard` (guard content: ACTIVE state + INFERENCE_RUNNING assessment/attempt + fence/generation/snapshot/lease equality). Every swap step verifies byte-exact pre/post trigger SQL. **`tr_result_insert_forbidden` remains byte-exact until that swap and is reinstated byte-exactly on revocation/barrier-restoration.**
4. **Immutable result/snapshot binding.** `inference_result` immutable insert-only; snapshot row digest equals the digest bound in the completion fence; publication atomically updates assessment, terminalizes attempt; no other writer path exists. Enforced by trigger lexing, never by cooperation.
5. **Current attempt/generation/fence/worker/lease CAS.** Publication requires `a.generation == s.current_generation == NEW.generation`, `a.state == 'INFERENCE_RUNNING'`, lease unexpired, worker/fence equality — the schema-level sketch exists in the signature proposal; the application-level reauthorization (consent, assignment, source, snapshot digest, tree, artifact, epoch) is enforced in the same write lock. **Fence tokens are consumed, not compared-and-kept.**
6. **Live consent + assignment reauthorization.** Publication rechecks the assignment row is the currently authorized row and consent is current at write time; revocation serializes with publication; post-revocation completion fails.
7. **Revocation / replay / crash recovery.** Revocation epoch strictly monotone; replay rejected; crash before commit rolls back wholly; no startup repair/migration; mixed/unknown state refuses startup; barrier-restoration operation separately authorized with row preservation.
8. **External high-water-anchor dependency.** Activation honored only while the external anchor (§9 of the admission design, or the granted A3 analogue) is available and at-or-above the local epoch; loss/rollback ⇒ fail closed. Local digest chains alone are insufficient (full-ledger restoration is undetectable locally).
9. **Populated-predecessor preservation.** Upgrade on a populated revision-08 database preserves every row: row counts per table recorded pre/post, `row digests` over canonical row encodings recorded pre/post, zero losses; FK integrity and trigger inventory identical except the single barrier swap; never rebuilt/dropped/truncated.
10. **Downgrade refusal and rollback.** Normal Alembic downgrade refuses (explicit error) once the activation scaffold lands; the only admissible rollback is the separately-authorized barrier-restoration path (revoke first, then atomically reinstate the original unconditional barrier preserving every row/trigger/audit record). Restore-from-backup is separately authorized offline recovery, never automatic.
11. **Single linear migration ownership.** Exactly one revision authorizes the A1 scaffold (number reserved only at grant time); C3 migration (Arena 2 lineage until then) must not touch `tr_result_insert_forbidden` or the activation scaffold's invariants until the activation is accepted and A3 is granted; integration order between A1 activation and C3 is governed by the cycle plan, not by this document.
12. **Resolution of G3/G4-class issuance semantics for ANY signature-bearing activation artifact** (mirror of the admission-design fix): no signature exists before the corresponding issuance grant; execution evidence binds to actual execution + successful cleanup; retrospective signatures over caller reports are not execution proof. (Cross-reference `docs/term1/TERM1_A1_2_R2_CONTEMPORARY_ADMISSION_DESIGN.md` §10.3.)

## 3. Exact invariants the disposable verification must keep enforcing (already in place)

`tests/backend/c2/test_a1_4_revision08_invariants.py` (3 tests, PASS on disposable DB; run with repo `python3`/CI interpreter against the `c2_schema` fixture):

- revision-08 alembic head; no `a3_*` objects; no `*activation*` objects; empty `inference_result`; `integrity_check == ok`; `foreign_key_check == []`.
- Exact 29-trigger name inventory and byte-exact normalized SQL (both term1 inventory and migration-08 document inventory via the existing `normalize_trigger_sql`; document inventory sourced from migration source of truth).
- `tr_result_insert_forbidden` byte-exact relative to `C2_TRIGGER_DEFINITIONS`.

These are executable checks now; they must stay green through any future A1.4 authoring, and any A1.4 PR must extend them rather than weaken them.

## 4. Implementation-entry checklist (gate for ANY future A1.4 authoring; none satisfied by this document)

1. Owner ratification of the A1.4 implementation design (separate, written).
2. The accepted activation design (the M′ direction plus the separately reviewed signature/custody scheme in `TERM1_A1_ACTIVATION_SIGNATURE_PROPOSAL.md`, amended as required).
3. Backup/restore drill on disposable populated fixtures with row-digest preservation proof.
4. Dormant scaffold implementation + verification on fabricated data; production path untouched; `tr_result_insert_forbidden` intact.
5. Independent CE review of the dormant candidate.
6. Separate authorization for any provisioning (keys) — never inferred.
7. Separate authorization for exact owner-local execution of the drill (if any) — never inferred.
8. Separate A3 grant before any activation; only then normal Alembic upgrade may reach the sealed scaffold revision; HTTP and startup never activate.
9. C3 (Arena 2) remains parked until its own cycle; no revision reserved anywhere; no schema changed in this cycle.

## 5. Non-goals restated

No migration is authored here; no revision number is reserved; the accepted schema is unchanged; `tr_result_insert_forbidden` is intact; no activation state exists in any database touched; no key material is created or accessed; no A3/B/C3 grant is implied; the historical admission path remains CLOSED; Arena 2 remains parked.
