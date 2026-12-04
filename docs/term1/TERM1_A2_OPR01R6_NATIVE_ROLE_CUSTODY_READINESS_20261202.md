# OPR-01-R6 — Role-Owned Key Custody, Encoded

**Lane** `ARENA_3` · **Checkpoint** `OPR_01_R6` · **date** 2026-12-02
**Branch** `arena/b7a7d9ec-cardioassist-ai`
**Based on** `bb807ff0ae354f3aaa15ae58636c2400dee7660a` (tree `47860813…`) — the R5 HEAD
Central accepted
**Preserved** Arena 1 `981fbf98…`, Arena 2 `1e5ada7e…`, Main `c6a6bdee…`;
V13-R5 native acceptance `3f14152` **15/15**. Nothing below relabels any of them.

R5 stopped at an authority-*schema* gap: there was nowhere in the approved material to
record who owns the reviewer's key, so the accepted evaluator judged it with the
**custodian's** SID and refused it. R5 proposed three role SIDs and was told to proceed.
R6 encodes them.

---

## 0. Verdict

| key | value |
|---|---|
| `CHECKPOINT` | `OPR_01_R6` |
| `AUTHORITY_SCHEMA` | **`/v3` store · `/v3` commitment · `/v2` approval · `/v2` reference** |
| `ROLE_OWNED_KEY_CUSTODY` | **`ENCODED`** — reviewer → reviewer SID, issuer → issuer SID, producer → custodian |
| `NATIVE_ROLE_CUSTODY_CONTRACT` | **`ENCODED_AND_MECHANICALLY_MEASURED`** — 84 assertions, §3 |
| `OWNER_NATIVE_QUALIFICATION` | `PREPARED_NOT_RUN` — real probe at a pinned path, §4 |
| `OPERATIONAL_MATERIAL_INVENTORY` | `SUPERSEDED_BY_R6`, schema-only delta — §5 |
| `THREE_PROCESS_REVIEW_CONTRACT` | `PRESERVED` — 3 distinct processes, §6 |
| `FOCUSED_REGRESSIONS` | `PASS` — **474 passed, 1 skipped, 0 failed** |
| `PORTABLE_PRESERVATION` | `PASS` — 3 / 11 / 0 / 1, 15153 B, `5A473200…A8057` |
| `ISSUANCE_ROLE_PURITY` | **`IMPOSSIBLE`** — recorded, not fixed; `.` below |
| `REAL_A2` | `NOT_RUN` |
| `OPERATIONAL_AUTHORITY_PROVISIONING` | `NOT_AUTHORIZED` |
| `ORIGINAL_ARTIFACT_ACCESS` | `NOT_AUTHORIZED` |
| `ORIGINAL_ARTIFACT_EXECUTION` | `NOT_AUTHORIZED` |
| `GENUINE_EVIDENCE_ISSUANCE` | `NOT_AUTHORIZED` |
| `A3` · `B` · `C3` · `MERGE` | `HOLD` · `HOLD` · `HOLD` · `HOLD` |

---

## 1. Identity, and what the numbers count

```text
MEASURED_COMMIT  6ab4360a6974ef074ae82073664a78123f76152b
MEASURED_TREE    8ee569c50b3f3e240b12e84db54d006e8e1e5f6b
BASE (R5 HEAD)   bb807ff0ae354f3aaa15ae58636c2400dee7660a
```

A document cannot contain the hash of the commit that writes it. The identity above is the
tree every measurement in §6 was taken on; the published HEAD is reported in the return
message and differs **only** by `docs/term1/` files. Verify with
`git diff 6ab4360 HEAD --stat`.

**Commit accounting.** `git rev-list --count bb807ff..HEAD` = **12**, `--merges` = **0**,
`--first-parent` = **12**; from R3, `d92471e..HEAD` = **66**. Linear, no rewrite, no squash.
Eleven of the twelve are the R6 code and test commits; the twelfth is this packet.

---

## 2. F01/F02 — the schema, and what it now binds

### 2.1 The three documents that carry the roles

| document | schema | closed field set | what it adds over R5 |
|---|---|---|---|
| `operational_anchor_store.json` | `…operational-anchor-store/v3` | **14** | `custodian_sid`, `reviewer_sid`, `issuer_sid` |
| `operational_anchor_commitment.json` | `…operational-anchor-commitment/v3` | **13** | the same three, digested **in order** over the store |
| `trust_anchor.json` (the approval) | `…operational-trust-anchor/v2` | **15** | the same three, so the approval cannot approve a store it disagrees with |
| `review_trust_reference.json` | `…review-trust-reference/v2` | — | the approved reviewer identity the reference was established for |

The superseded versions — store `/v1` and `/v2`, approval `/v1`, reference `/v1` — are
refused **by name** (`superseded_schema`). **There is no migration**: a pre-R6 store must be
re-authored. A migration path would be a code path that rewrites an approval, which is the
one thing an approval must not have.

### 2.2 The SID rule is one rule, enforced once

`authority.require_canonical_sid` — `^S-1-[0-9]+(?:-[0-9]+){1,14}$`, ≤ 68 chars, pairwise
distinct, and never `S-1-0-0` (`NO_WORKER_ACCOUNT`, the restricted worker). Thirteen
non-canonical forms are refused **without normalisation** (`S-1-5-21-…-1 ` with a space, a
lowercase `s-1-…`, a URI form, a `.\account` form, a bare account name, a `*S-…` and so on):
a value that is accepted must be the value that was written.

A **collapsed** pair of SIDs is refused — three roles that name the same identity are one
role with three labels, and the whole point of R6 is that they are not interchangeable.

### 2.3 What the commitment covers, in the order it covers it

The commitment is a digest over `COMMITMENT_FIELDS`, and the store is digested over
`STORE_FIELDS`. Both include the three SIDs, so a store whose SIDs are edited after
commitment is refused at the digest, and an approval whose SIDs disagree with the store's is
refused at the approval. This is the property R5 could not express: **the owner of the
reviewer key is now an approved fact that is covered by the approval chain.**

---

## 3. F03/F04/F05 — the mechanism, measured

### 3.1 The reader now takes its own role's SID

| consumer | R5 (superseded) | R6 |
|---|---|---|
| `_reviewer_key` | judged under `custodian_sid` | judged under `reviewer_sid` |
| `phase_issue` / `phase_verify` | judged under `custodian_sid` | judged under `issuer_sid` |
| producer key | custodian | custodian — unchanged |

`verify_protected_storage` gains one PUBLIC parameter, `expected_owner_sid`, and one report
section, `role_policy`, recording `{judged_under, approved_owner_required,
owner_is_approved_role}`. Its **nine** `checks` are unchanged; the owner requirement is
deliberately *not* a tenth check, so no existing consumer's check set moves. The refusal is
`owner_not_the_approved_role`.

Measured on the accepted evaluator with synthetic descriptors:

| situation | judged under | outcome |
|---|---|---|
| reviewer key, reviewer-owned descriptor | reviewer SID | `ok` |
| the same key | custodian SID | `untrusted_stage_owner` |
| issuer key, issuer-owned descriptor | issuer SID | `ok` |
| the same key | custodian SID | `untrusted_stage_owner` |
| custodian+reviewer shared DACL | custodian SID | `untrusted_stage_owner` |
| custodian+reviewer shared DACL | reviewer SID | `unauthorized_stage_principal` |
| worker SID holding read | any role | refused, both ways |
| custodian holding write | custodian SID | `ok=True` — **no mutable/immutable distinction** |

The last row is a **finding, not a fix**: the evaluator cannot tell a mutable object from an
immutable one, and R6 reports it rather than changing a policy that was accepted.

### 3.2 F04 — the reviewer can hold the public authority without the store

`public_authority_copy_document` / `verify_public_authority_copy` /
`PublicAuthorityCopyRefusal`, `read_public_authority_copy`, `phase_review(
public_authority_copy=…)`, `--public-authority-copy`. A copy reproduces the commitment, is
refused if altered at the digest, carries **no** private marker, and is **not an
authority**: it can satisfy the loader's public half and nothing else.

### 3.3 F04 — issuance reaches role custody, and role purity is still impossible

`phase_issue` must install the operational boundary **in its own process**, and that
installation takes the **producer** key. So R6 reports, rather than hides, this:

| reported fact | value |
|---|---|
| `issuance_key_judged_under` | `APPROVED_ISSUER_SID` |
| `boundary_context_established_with` | `PRODUCER_KEY_IN_THIS_PROCESS` |
| `issuance_context_role_purity` | `ISSUER_ROLE_NOT_ISOLATED_FROM_CUSTODIAN_CONTEXT` |
| `issuer_holds_producer_key` | `false` |
| `genuine_issuance` | `NOT_AUTHORIZED` |

**This is the one thing R6 could not fix and does not claim to.** It is architectural: the
issuing process must hold producer material to install the boundary, so the issuer's context
is not isolated from the custodian's. Fixing it means changing when the boundary is
installed, which is outside these three fields.

### 3.4 F05 — the object matrix, stated instead of assumed

`OBJECT_MATRIX` covers **nine** object classes — `anchor_store`, `anchor_commitment`,
`trust_anchor_approval`, `reviewer_key`, `issuance_key`, `producer_hmac_key`, `session`,
`review_package`, `review_trust_reference` — each with owner, readers, writers, policy and
transfer. One row is deliberately a **non-claim**: `session` is
`MUTABLE — exclusive-lock RMW + MAC, NOT this ACL policy`. A matrix that claimed the session
was immutable storage would be a matrix that lied about one of its rows.

### 3.5 Platform honesty

Role-owned custody is `APPROVED_ROLE_SID_NATIVE` **only** on `sys.platform == "win32"`.
Everywhere else it is `verified: None` with `UNVERIFIABLE_ON_THIS_PLATFORM`, surfaced as
`reviewer_key_custody` / `issuance_key_custody` — with a test that proves a simulated
`authority.os == "nt"` cannot make the native check pass. `require_role_identity(
required=False)` is the only relaxation, used only by review/issue/verify, and a *measured*
mismatch is always refused.

---

## 4. F06 — the native qualification, corrected

R5's §4 was rejected for six specific reasons. Each is a change in the artifact, not a
promise:

| R5 defect (Central) | R6 correction | pinned by |
|---|---|---|
| leftover placeholder in the probe | the probe is `scripts/qualify_opr_r6_native_roles.py`, a real file, hash-pinned before it runs | `test_r6_f06_there_is_no_placeholder_function_anywhere_in_the_probe` |
| passwords not secure, standard-user check absent | `getpass` per role, never in argv or env, buffers zeroed; every logon **measured** through the token, and admin/SYSTEM refused | `…_passwords_are_never_taken_from_argv_or_the_environment`, `…_identity_is_measured_from_the_token…` |
| elevated-created files treated as another account's | ownership verified **after** setup with `(Get-Acl …).Owner` + `AreAccessRulesProtected` + a closed principal set; mismatch aborts | `…_verifies_ownership_with_get_acl_not_with_icacls_alone` |
| `runas` start-up treated as the child's result | no `runas`, anywhere; `run_process_with_logon` + Job containment, the child writes its own JSON, an **absent** document is a refusal | `…_runas_is_absent…`, `…_the_parent_refuses_an_absent_child_result` |
| exit codes unchecked | `function Assert-Exit` after every account and ACL command | `…_checks_exit_codes_on_every_account_and_acl_command` |
| key files printed to show access | nothing prints key bytes: the child reports a byte **count** and a one-way **digest** | `…_no_reporting_path_can_emit_key_material` |

`OWNER_NATIVE_QUALIFICATION=PREPARED_NOT_RUN`. No account was created, no ACL set, no host
touched from Arena. Run on a non-Windows host, the probe prints `verdict=BLOCKED`,
`blocked_by=native_host_required`, and exits **1**.

---

## 5. F07 — the inventory, superseded rather than withdrawn

`…OPR01R5_OPERATIONAL_MATERIAL_INVENTORY…md` stays as written; R6 does not change **what**
must exist, only **who may own it**. The delta is
`docs/term1/TERM1_A2_OPR01R6_OPERATIONAL_MATERIAL_INVENTORY_SUPERSESSION_20261202.md`:

* store `/v3` 14 fields, commitment `/v3` 13, approval `/v2` 15 — the R5 rows said 11/12;
* §2.6's "the evaluator cannot currently judge the reviewer key" is **resolved**, and the
  document names which identity now judges it;
* §3.1's "schema gap, stop and propose" is **closed by the proposal being approved and
  implemented**, with no migration;
* the two gates (`OPERATIONAL_AUTHORITY_PROVISIONING`, `ORIGINAL_ARTIFACT_ACCESS`) are
  **unchanged and still closed**.

Every row of the inventory is still **ABSENT**. R6 changed the shape of the documents that
would be provisioned; it provisioned none.

---

## 6. Verification scope

| selection | result |
|---|---|
| focused set, **19 modules** (R6 schema, R6 custody, R6 probe, R6 documents, R6 packet, OPR-01 owner interface, chain connectivity, R2, R1, R4×2, R5×2, storage policy, boundary installation, implementation, issuance, native runner, empirical native integration) | **474 passed, 1 skipped, 0 failed** (210 s) |
| R6 modules alone | **50 + 34 + 14 + 11 + 11 = 120 passed** |
| portable campaign, this HEAD | **3 / 11 / 0 / 1**, 15153 B, `5A473200…A8057`, `terminal=COMMITTED` |
| handoff evidence, this HEAD | **3 distinct processes**, `record_digest=4c430ea4…cc3b`, `review_digest=15f64d5c…7d57`, reviewer `boundary_installed=false`, `operational_mac_key_obtained=false`, `public_authority=OK` |
| V13-R5 native acceptance | `PRESERVED_15_OF_15` — not re-run, not relabelled |
| wider qualification | **carried forward unchanged: 2402 passed, 8 failed, 20 skipped, 35 errors** |

The `review_digest` differs from R5's because the reference now carries `reviewer_sid` and
the schema version — the change R6 makes. The record digest is unchanged, which is the
point: the evidence did not move, the custody declaration did.

**The wider qualification is not green and is not described as green.** Its 8 failures and
35 errors are the pre-existing set carried from R5, none of them in a module this checkpoint
touches.

---

## 7. What R6 did not do

* No genuine key, no original artifact byte, no operational authorization, no evidence.
* No owner-host change: no account created, no ACL set, no probe executed.
* No migration of any superseded document — refused by name instead.
* No loosened policy: the only relaxation is `required=False`, it is used by three phases,
  and a measured mismatch still refuses.
* No change to the nine `checks`, and no tenth check added to carry the owner requirement.
* No claim that issuance role purity is solved. §3.3 records it as impossible here.
* No relabelling of any preserved lineage, and no rewrite of history: 12 linear commits.

**Stop for Central review.**
