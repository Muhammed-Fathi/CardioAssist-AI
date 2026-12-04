# OPR-01-R6/F07 — Inventory supersession and the distinction R6 introduces

**Status:** `OPERATIONAL_MATERIAL_INVENTORY=SUPERSEDED_BY_R6`, `R6_CHANGES=SCHEMA_ONLY`,
`OPERATIONAL_PROVISIONING=NOT_AUTHORIZED`.

`docs/term1/TERM1_A2_OPR01R5_OPERATIONAL_MATERIAL_INVENTORY_20261202.md` is **not withdrawn**.
It was accurate for the tree it was taken on, and R6 does not change a single row of what
must exist. What R6 changes is **who may own each piece of it**, and that change is why the
R5 document's §3.1 reads today as an open gap when it is in fact a closed one. This
document is the delta; where they disagree, **this one is current**.

---

## 1. The one distinction R6 introduces

R5 concluded: *"role-key custody is a **schema** gap, not a coding gap"* — there was nowhere
in the approved material to record which identity owns the reviewer's key, so the accepted
evaluator judged the reviewer's key with the **custodian's** SID and refused it.

**R6 closes that gap in the schema, and only in the schema.** The store, the commitment and
the approval now name **three distinct approved role identities**, and every role-key reader
takes the SID of *its own* role:

| consumer | R5 (superseded) | R6 (current) |
|---|---|---|
| `_reviewer_key` | judged under `public["custodian_sid"]` | judged under `REVIEWER_SID` |
| `phase_issue` / `phase_verify` (issuance key) | judged under the custodian SID | judged under `ISSUER_SID` |
| producer key | custodian | custodian — **unchanged** |
| store / commitment / approval | custodian | custodian — **unchanged** |

So the statement to carry forward is: **the reviewer key and the issuance key are no longer
judged by the custodian's identity; the producer key still is.** That is a difference in
*identity*, and it is a difference in nothing else — the evaluator, the nine checks, the
refusal codes, and the "custodian holds write" finding are all exactly as R5 measured them.

---

## 2. The rows R6 changes

Everything in §2.1–§2.9 of the R5 inventory still holds **except** the cells below.

| R5 row | R5 text (superseded) | R6 text (current) |
|---|---|---|
| §2.2 `operational_anchor_store.json` | "v2, closed **11**-field set" | **`/v3`, closed 14-field set** — the 11 fields plus `custodian_sid`, `reviewer_sid`, `issuer_sid`. Still **ABSENT**; still owner-authored; still unwritable by the interface. |
| §2.2 `operational_anchor_commitment.json` | "digest of the store" | **`/v3`, closed 13-field set** — the pre-R6 ten fields plus the same three SIDs, in order. Still **ABSENT**. |
| §2.3 `trust_anchor.json` | "closed **12**-field set" | **`/v2`, closed 15-field set** — the pre-R6 twelve plus the same three SIDs. Still **ABSENT**; still must sit beside the store. |
| §2.6 `review_private.key` | "R5/F01 proves the accepted evaluator **cannot currently judge it** under the custodian SID (§3 stop)" | **Resolved.** The key is judged under the **reviewer** SID. The evaluator always *could* judge it; what was missing was the recorded owner. |
| §2.6 `issuance_private.key` | "same evaluator question … inherits the identical contradiction" | **Resolved for judgement**, with one blocker that remains (§3.2 below). |
| §2.9 `review_trust_reference.json` | "`schema_version=…/v1`" | **`/v2`** — adds the originating role SIDs; `/v1` is refused **by name** with no migration. |
| §3.1 | "a schema gap … adding a role SID is an authority-schema change, stop and propose" | **Proposed in R5, approved, and now implemented.** `/v1` and `/v2` stores are refused as `superseded_schema`; there is **no migration**, so a pre-R6 store must be re-authored, not upgraded. |

**Unchanged rows, stated so their absence from this table is not read as an oversight:**
the producer key, the execution authorization, the captured six siblings, the consumption
state and completion ledger, the review package and expectation, `review.json`,
`issued.json`, and the ratified artifact constants. Not one of them changed in R6.

---

## 3. What R6 does NOT change, and must not be read as having changed

### 3.1 Nothing is provisioned

`OPERATIONAL_AUTHORITY_PROVISIONING=NOT_AUTHORIZED` **and**
`ORIGINAL_ARTIFACT_ACCESS=NOT_AUTHORIZED` are both unchanged. R6 changed the shape of the
documents that would be provisioned; it provisioned none of them. Every store, commitment,
approval, key and `review_trust_reference` in the R5 inventory is still **ABSENT**.

### 3.2 Issuance role purity is still impossible — and now measured

`phase_issue` must install the operational boundary **in its own process**, and that
installation takes the **producer** (custodian) key. R6 records this instead of hiding it:

| reported fact | value |
|---|---|
| `boundary_context_established_with` | `PRODUCER_KEY_IN_THIS_PROCESS` |
| `issuance_context_role_purity` | `ISSUER_ROLE_NOT_ISOLATED_FROM_CUSTODIAN_CONTEXT` |
| `issuer_holds_producer_key` | `false` |

The *issuance key* is now judged under the **issuer** SID — that half is resolved. The
*context* of the issuing process is not isolated, and no schema change can isolate it. This
is an **architectural** stop, not a schema stop, and it is recorded in the R6/F04 tests.

### 3.3 Native custody is unverified off Windows, by declaration

On any platform other than Windows the role-owned files report
`verified: None` with `UNVERIFIABLE_ON_THIS_PLATFORM`, surfaced as `reviewer_key_custody` and
`issuance_key_custody`. That is **not** a pass. `OWNER_NATIVE_QUALIFICATION=PREPARED_NOT_RUN`
is the honest state, and the procedure is
`docs/term1/TERM1_A2_OPR01R6_NATIVE_ROLE_CUSTODY_QUALIFICATION_20261202.md`.

### 3.4 The evaluator's two limits are unchanged

`verify_protected_storage` still cannot distinguish a mutable object from an immutable one,
and still accepts a custodian holding write. R6 reports both and fixes neither; changing the
evaluator is outside this round's authority.

---

## 4. Material that R6 ADDS to the inventory

| item | state | why it exists |
|---|---|---|
| three approved role SIDs (custodian, reviewer, issuer) | **ABSENT** — values supplied by the owner, never generated | the store/commitment/approval must name them; a default would be a forged assignment |
| the role SIDs must satisfy `CANONICAL_SID` | **ENFORCED** | `^S-1-[0-9]+(?:-[0-9]+){1,14}$`, ≤ 68 chars, pairwise distinct, never `S-1-0-0` |
| `authority\public_authority_copy.json` (optional transfer copy) | **ABSENT** | lets the reviewer hold the public authority without custody of the store; it reproduces the commitment and is refused if altered |
| `scripts/qualify_opr_r6_native_roles.py` (the native probe) | **PRESENT, NOT RUN** | pinned by SHA-256 in the qualification procedure; synthetic material only |

---

## 5. What an owner must do differently in R6

The order is unchanged; the *number of identities* it names is not.

1. Decide **three** standard-user accounts (custodian, reviewer, issuer), not one. They must
   be pairwise distinct, and none may be an administrator or SYSTEM.
2. Author the store as **`/v3`** with all three SIDs, then the commitment against that exact
   store. A commitment over a `/v1` or `/v2` store is refused.
3. Author the approval as **`/v2`** naming the **same** three SIDs. A store/approval SID
   disagreement is refused at the digest.
4. Set the reviewer key's DACL to the **reviewer** SID and the issuance key's to the
   **issuer** SID. The producer key stays with the custodian.
5. Verify ownership **after** creation (`Get-Acl ... .Owner`), not from the fact that
   `icacls` returned zero — the R5 procedure's error, corrected in §4 of the R6 procedure.

Step 5 is the one that is easy to get wrong and impossible to notice afterwards: an object
created by an elevated shell is owned by `Administrators`, and no DACL grant makes it belong
to the role.

**Stop for Central review.** No step of this document has been executed.
