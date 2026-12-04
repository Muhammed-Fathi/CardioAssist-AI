# OPR-01-R5/F05 — What must exist before the genuine A2 run

**Status:** `OPERATIONAL_MATERIAL_INVENTORY=COMPLETE`, with **explicit gaps**.
No genuine key was generated, no original artifact was touched, no authority was
provisioned. Every row below distinguishes what is **ABSENT**, what is **PRESENT but
NOT VERIFIED**, and what is **VERIFIED** — and nothing is assumed to exist.

This inventory was taken by inspecting the accepted tree at the published HEAD
(`MEASURED_COMMIT 9109261`, tree `8f29d1e1…959f3`) and the accepted loader code. It is a
statement about **code and required material**, not about any owner directory.

---

## 1. Legend

| code | meaning |
|---|---|
| **ABSENT** | does not exist anywhere in this repository, and cannot be created here (`NOT_AUTHORIZED`) |
| **PRESENT_NOT_VERIFIED** | the *consumer* exists and is reviewed; the *material* it would read is not present, or its protection has never been verified on the owner host |
| **VERIFIED** | exists, is consumed by reviewed code, and its verification has actually been observed |

Nothing in this checkpoint is **VERIFIED** in the operational sense, because no owner-host
operation has been performed. The one thing that IS verified is the consumer contract.

---

## 2. The inventory

### 2.1 Producer authentication material

| item | state | source / authorized creation |
|---|---|---|
| `secrets\producer_hmac.key` — 32-byte HMAC key, custodian custody | **ABSENT** | generated once by the owner, in custodian custody; **never** by this interface (`test_f06_the_module_can_generate_no_key_material` asserts no generation path exists). Consumed by `install`, `review-prepare`, `review-accept`, `issue`, `verify` via `_read_key_file(..., custodian=…)`. |
| the boundary the key unlocks | **PRESENT_NOT_VERIFIED** | `empirical_authority.install_operational_boundary` → `provision_boundary(test_only=False)`. Hard-wired to the ratified artifact identity; this is the §3 blocker. |

### 2.2 Operational anchor store and commitment

| item | state | source / authorized creation |
|---|---|---|
| `authority\operational_anchor_store.json` (v2, closed 11-field set) | **ABSENT** | `authority.ANCHOR_STORE_SCHEMA` / `STORE_FIELDS`. Owner-authored from the approved deployment, the reviewed commit/tree, the ratified artifact identity, and the three role public keys. **No interface command writes it** — correctly, since a store the interface could write would be a store the interface could forge. |
| `authority\operational_anchor_commitment.json` | **ABSENT** | `authority.canonical_store` digest, independently recorded. Consumed by `load_operational_authority`. |

**Gap, stated:** the store is the root of every other binding, and its contents are
themselves an approval. There is no reviewed *builder* for it — an owner writes it by hand
from approved values. That is defensible (an approval should not be machine-generated from
the thing it approves) but it means one transcription error produces a store that refuses.
The failure is fail-closed, which is the right direction.

### 2.3 Approved trust anchor (the approval)

| item | state | source / authorized creation |
|---|---|---|
| `authority\trust_anchor.json` (closed 12-field set) | **ABSENT** | `interface.TRUST_ANCHOR_FIELDS`. Must sit **beside the store**: R4/F04 made `load_trust_anchor` verify it as protected storage under the store's own custodian, with no skip branch. An approval elsewhere is refused `approval_without_protected_store`. |

### 2.4 Execution authorization

| item | state | source / authorized creation |
|---|---|---|
| `authorization.json` | **ABSENT** | `phase_authorize` consumes it; the authorization document itself is issued by the owner's process, outside this interface. `ORIGINAL_ARTIFACT_ACCESS=NOT_AUTHORIZED` gates the step that would use it. |

### 2.5 Ratified policy and registry entry

| item | state | source / authorized creation |
|---|---|---|
| ratified original artifact identity (`empirical_candidate.ORIGINAL_ARTIFACT`) | **PRESENT** (constants) | published constants in the reviewed tree. Naming them reads **no bytes**. |
| the artifact's six sibling bytes | **ABSENT / NOT AUTHORIZED** | `ORIGINAL_ARTIFACT_ACCESS=NOT_AUTHORIZED`. `authorize` cannot complete without them — this is the single genuine blocker. |
| registry entry for the run | **PRESENT_NOT_VERIFIED** | `empirical_ledger.CompletionLedger` under the approved state dir; it is created by a run, so it cannot exist before one. |

### 2.6 Reviewer and issuance key custody

| item | state | source / authorized creation |
|---|---|---|
| `review_private.key` — reviewer custody | **ABSENT** | reviewer-owned, outside the custodian's stage. R5/F01 proves the accepted evaluator **cannot currently judge it** under the custodian SID (§3 stop). |
| `issuance_private.key` — issuance custody | **ABSENT** | independent role; consumed by `issue`/`verify`. Same evaluator question: `phase_issue` reads it via `_read_key_file(..., custodian=…)`, so it inherits the identical contradiction. **Explicitly reconciled in §3.** |
| `execution_authorization` key pair | **ABSENT** | public half in the store; private half in the owner's custody. |

### 2.7 Captured original artifact inventory

| item | state | source / authorized creation |
|---|---|---|
| `captured\` — the six siblings, captured | **ABSENT / NOT AUTHORIZED** | produced by an authorized capture of the ratified artifact. `_captured_inventory` requires the directory to sit under the approved `artifact_root`. |

### 2.8 Durable consumption state and completion ledger

| item | state | source / authorized creation |
|---|---|---|
| `consumption\state.json` (the APPROVED state dir) | **ABSENT** | created by a real `execute`; `LocalConsumptionState`. Named by the approval, so it cannot be supplied per-invocation. |
| `consumption\completion_ledger.json` | **ABSENT** | `CompletionLedger`; written by `CompletionSite.finish`. |
| the mandatory disposition | **ENFORCED** (R5) | `review-prepare` now requires COMMITTED + executed + CONSUMED + not reserved before emitting a package. |

### 2.9 The review handoff documents

| item | state | source / authorized creation |
|---|---|---|
| `review_package.json` / `review_expectation.json` | **ABSENT** | produced by `review-prepare` from a genuine run. |
| `review_trust_reference.json` | **ABSENT** | produced by the operator procedure in `…R5_INDEPENDENT_REFERENCE_PROCEDURE…md`. |
| `review.json` (signed) | **ABSENT** | produced by the reviewer. |
| `issued.json` | **ABSENT** | produced by `issue`, after `review-accept`. |

---

## 3. The two explicit gaps R5 must report as gaps

### 3.1 Role-key custody is a **schema** gap, not a coding gap

`_reviewer_key(reviewer_key_file, custodian=public["custodian_sid"])` judges the reviewer's
key with the **custodian's** SID. R5's matrix shows the consequence precisely:

* the descriptor a reviewer key *needs* is **correct** and the accepted evaluator **accepts
  it under the reviewer's own identity**;
* the identical descriptor is refused `untrusted_stage_owner` when the accepted caller
  judges it with the custodian's SID.

So the contradiction is not in the evaluator — it is that **there is nowhere in the
approved material to record which identity owns the reviewer's key**:

* `authority.STORE_FIELDS` is a **closed 11-field set**, and the commitment covers it
  **in order**;
* `interface.TRUST_ANCHOR_FIELDS` is a **closed 12-field set**.

Adding a role SID to either is an **authority-schema change**, which §3 of the round says
to stop and propose rather than perform. It is proposed in §4.

The same applies to the **issuance** key: `phase_issue` and `phase_verify` read it with the
custodian SID too, so the issuance contract is *not* currently reconciled with independent
issuance custody. R5 states this rather than fixing it inside a bounded round, and notes
that the genuine issuance gate itself is untouched (`GENUINE_EVIDENCE_ISSUANCE` remains
`NOT_AUTHORIZED`).

### 3.2 Independence of the review reference is **organizational**

`transfer=OWNER_AUTHORIZED_OFFLINE_TRANSFER` is a route declaration. R5 strengthens the
*binding* (the reference now covers 12 evidence fields plus a re-derived digest, §F03), but
it does not manufacture non-repudiation. Doing so needs an approved signing role for the
operator — the same schema stop.

---

## 4. Minimal design proposal (the stop §3 asks for)

Only what is needed, nothing more:

1. **Store:** add one field `reviewer_sid` (and optionally `issuer_sid`) to `STORE_FIELDS`,
   bump `ANCHOR_STORE_SCHEMA` to `/v3`, and extend `COMMITMENT_FIELDS` identically so the
   commitment keeps covering the whole document. v2 continues to be **refused**, never
   upgraded silently — the existing supersession rule already does this for v1.
2. **Approval:** add `reviewer_sid` / `issuer_sid` to `TRUST_ANCHOR_FIELDS`, bump
   `TRUST_ANCHOR_SCHEMA` to `/v2`, so an approval states the identities it approves.
3. **Interface:** `_reviewer_key` and the issuance key reader take the **approved** SID for
   their own role; the custodian SID is used only for custodian-owned material. No SID is
   ever taken from a caller.
4. **Unchanged:** `evaluate_stage_handle_dacl_policy`, `STORAGE_POLICY`,
   `verify_protected_storage`, the review signature contract, and every genuine gate.

Cost: one schema bump per document, two field additions, three call-site changes. No new
evaluator, no new role, no policy loosening.

---

## 5. What is VERIFIED at this checkpoint

| claim | how |
|---|---|
| the three-process review contract | R4's three-process suite, preserved and re-run: 13 passed |
| the reviewer holds no producer secret | measured in a separate interpreter (R4 §4) |
| the package/reference binding covers the evidence set | new R5 tests, both directions |
| the mandatory disposition is required | new R5 test: a burned run cannot be prepared |
| the policy's per-object decisions | R5 matrix, real evaluator, 17 tests |
| the interface generates no key material | `test_f06_the_module_can_generate_no_key_material` |

Everything in §2.1–2.9 is **ABSENT**. The genuine run stays `REAL_A2=NOT_RUN`.

**Stop for Central review.**
