# Term 1 A1.2-R2 — Prepared owner decision: contemporary admission of the historical bundle (for decision; not executed; not inferred)

- **Status:** `PREPARED_FOR_OWNER_DECISION` — this document executes nothing, infers nothing, authorizes nothing, and reopens nothing.
- **Date:** 2026-12-01 (UTC) · **Branch:** `arena/86a17d3f-cardioassist-ai` · **Stage:** A1.2-R2 of the Candidate-A checkpoint (A1 authorized; A2/A3/B not)
- **Governance:** `HISTORICAL_MARKER_PROVENANCE=UNRESOLVED` · `HISTORICAL_ADMISSION=CLOSED` · `A1_2=CORRECTION_REQUIRED` (at preparation time) · `A2=NOT_RUN` · `A3=NOT_AUTHORIZED` · `B=NOT_AUTHORIZED` · `C3=READINESS_ONLY`

---

## 0. What this document is — and is not

Central Engineering (A1.2-R2, finding R2-05) directed preparation of **one precise owner decision** on *contemporary admission*: an admission path, if the owner ever wants one, that authenticates the bounded historical bundle **as it exists today** and records only what present-day evidence can establish. This document prepares that decision. It does **not**:

- reopen historical marker provenance discovery (see `TERM1_A1_2_R1_HISTORICAL_MARKER_PROVENANCE_PROCEDURE.md`; the marker remains `UNRESOLVED` and is expected to remain so);
- execute any procedure, create any key, access any historical artifact, deserialize anything, or modify any historical evidence;
- infer, imply or pre-commit the owner's choice; the owner may choose either option, or neither;
- change any refusal, gate or default: without an explicit owner grant, historical admission remains `CLOSED` in every environment.

## 1. The one decision

> **Decision Q (contemporary admission):** Should a *separate, separately ratified* admission path be designed and, only later, authorized — one that admits the bounded historical bundle based solely on present-day, independently verifiable authenticated evidence, recorded explicitly as **contemporary verification with historical provenance UNRESOLVED** — or should no such path be designed and historical admission remain permanently closed?

The owner must answer **one** of:

### Option A — No contemporary admission (historical admission stays closed)

- Historical bundle remains permanently unloadable in this project; no admission design work begins.
- Historical marker provenance remains `UNRESOLVED` indefinitely; the `SYNTHETIC_FIXTURE_ONLY_HISTORICAL_UNRESOLVED` marker classification stands; no owner record is created beyond this decision's recording.
- A2 for the historical bundle is never run; `A2=NOT_RUN` is the terminal state for this artifact.

### Option B — Design a contemporary admission path (design only; nothing authorized to run)

If selected, the owner would commission a *separately reviewed* design — drafting and independent review, not execution — with at minimum these binding properties:

1. **Labelling, in every record and verdict produced by any such path:** `historical provenance: UNRESOLVED`; verdicts may assert only present-day facts (e.g. "this exact byte inventory, authenticated today under this key custody, deserialized under these pins, produced these synthetic-or-fixture outcomes") and may never assert, imply or encode historical producer identity, historical reproducibility, historical marker validity, clinical validity, A3, B, or activation.
2. **Basis in present-day authenticated evidence only:** the exact captured bytes today, their digests, a pinned signed-manifest authentication under a named, independently controlled key, the exact tested runtime pins, and independently reviewed custody of this machine/session at verification time. No back-fill of history: nothing about the original 2026-10 production run can be established, and every artifact produced by the path must say so.
3. **Explicit separation from A2:** an Option B design is not an A2 grant wording, does not amend `TERM1_A1_EMPIRICAL_RATIFICATION_DRAFT.md` in place, and cannot "launder" an empirical pass into historical provenance. If a future A2 procedure is ever desired it requires its own grant, its own review, and explicit ratification of the relevant schemas — none of which this decision provides.
4. **Owner-local custody and two-account discipline** identical in kind to the accepted A1.1-R2 native procedure, applied to the real bundle, on the owner's workstation, under owner control — never in Arena, never in CI, never in a shared environment.
5. **Explicit recorded UNRESOLVED statement** carried in the design, in its tests, in its verdicts and in any publication — e.g. a mandatory field or sentence fixed at design freeze. A contemporary admission path that can emit a record without the UNRESOLVED statement fails its own acceptance review.
6. **Stop conditions:** any step in the design that would require access outside the owner-local boundary, any claim beyond present-day facts, or any ambiguity in the marker's status fails closed and returns to the owner.

Option B authorizes **design work only**. Executing any contemporary admission against the real bundle would require a further, explicit owner grant after independent design review, and would still leave `HISTORICAL_MARKER_PROVENANCE=UNRESOLVED` in every artifact it produces.

## 2. What does not exist and must not be assumed

- There is no current mechanism, in this repository or anywhere reachable from it, by which present-day evidence can establish historical provenance. Any document, comment, variable name or reviewer remark that suggests otherwise is a defect to be corrected.
- There is no ratified schema, grant, key, custody chain, or procedure for contemporary admission today. The PROPOSED evidence schemas in `term1_ai_worker/empirical_authorization.py` are review artifacts; they are unratified and are not, by themselves, an admission path.
- Nothing in A1.2-R2 (or any prior A1.x work) executes Option B, reserves it, or preferences it. Option A is the status quo and imposes no new work.

## 3. How the owner answers

The owner (not this document, not Arena, not Central Engineering acting alone) records one of:

- `CONTEMPORARY_ADMISSION=DECLINED` (Option A), or
- `CONTEMPORARY_ADMISSION=DESIGN_COMMISSIONED` (Option B; design-phase authorization only, with named reviewers),

in the owner's decision record of choice (the A1.2 verification document's decision log or the owner's notebook — per the owner's established practice). Until such a record exists, the operative state is exactly today's: `HISTORICAL_ADMISSION=CLOSED`, `HISTORICAL_MARKER_PROVENANCE=UNRESOLVED`, and no contemporary admission design exists.

## 4. Non-goals

No historical artifact access; no historical deserialization; no inference activation; no database migration; no marker re-provenancement; no provisional approval of the ratification draft; no weakening of any refusal; no merge; no publication outside the assigned branch; no change to A2/A3/B/C3 status.

---

## 5. Owner decision of record — 2026-12-01 (additive; supersedes §0–§3 stasis only)

Central Engineering records, from the owner's 2026-12-01 directive for this checkpoint, the
following decision of record:

- **`CONTEMPORARY_ADMISSION=DESIGN_COMMISSIONED`** (Option B) — **design-phase authorization only**.
- **Commissioned:** preparation, in this repository, of ONE concise implementation-oriented
  contemporary-admission design (`TERM1_A1_2_R2_CONTEMPORARY_ADMISSION_DESIGN.md`), followed by
  independent design review by Central Engineering.
- **NOT commissioned, NOT granted, NOT inferred:** execution of any contemporary admission against
  the real bundle; access to the historical bundle or any historical artifact; historical
  deserialization; access to any real private key; issuance of any historical evidence record; A2;
  A3; B; persistence; patient-visible display; merge; clinical deployment claim.
- The design must reuse the accepted A1.1-R2 native custody implementation and the A1.2-R2/R3/R4
  synthetic-verified conditional architecture — it must NOT rebuild or fork a second verification
  architecture.
- **Owner retains final ratification.** Central Engineering reviews the design independently; only
  the owner can ratify it, and only the owner can later grant execution (a separate, explicit
  grant, not given by this record). Publishing or reviewing the design is not ratification.
- **Provenance stays UNRESOLVED.** Every artifact of the design and of any future execution must
  carry this verbatim statement: `historical provenance: UNRESOLVED`, and may never assert, imply
  or encode historical producer identity, historical reproducibility, historical marker validity,
  clinical validity, A3, B or activation. `HISTORICAL_MARKER_PROVENANCE=UNRESOLVED`,
  `HISTORICAL_PRODUCER_VERSIONS=UNPROVEN`, `HISTORICAL_REPRODUCIBILITY=UNPROVEN` remain in force.
- `HISTORICAL_ADMISSION=CLOSED` remains in force in every environment. No code gate in
  `term1_ai_worker/verify_local_bundle.py` was modified by this decision, and none may be modified
  under design-phase authorization.
- This decision does not reopen historical marker provenance discovery, does not re-litigate
  A1.2-R3/R4 or the A1.1-R2 acceptance, and does not modify any historical record.
