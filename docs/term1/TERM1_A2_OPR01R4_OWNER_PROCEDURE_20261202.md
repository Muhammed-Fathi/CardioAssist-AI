# OPR-01-R4 — Owner procedure for the final published candidate

**Status:** `OWNER_PROCEDURE=READY_TO_ISSUE`, `EXECUTED=NO`.
Nothing in this document has been run on the owner host. It is the procedure only.

**Pinned candidate.** Every step below runs against **one** commit, verified before
anything else:

| value | source |
|---|---|
| `EXPECTED_HEAD` | `9109261e85cc320e8d374c0d27aa6f547d66a4e5` — the **measured** commit |
| `EXPECTED_TREE` | `8f29d1e14226df6dfb793efcbdf8ebc6b80959f3` — the **measured** tree |

R3 pinned an **earlier executable commit** and the executable content moved under it. This
document is pinned to the tree that contains `operational_interface.py` as this checkpoint
describes it, which is the tree the evidence in the packet was measured on.

**Pinning caveat, stated so it cannot be missed.** `MEASURED_COMMIT` is the commit the
measurements were taken on. The branch HEAD published with this checkpoint is *later*
than it and differs **only** by `docs/term1/` files — no executable file. If the owner
pins `EXPECTED_HEAD` to the published HEAD instead, `git status --porcelain` will still be
empty and `verify_running_source` will still accept it, because it compares the running
tree to the **anchor**'s commit, not to this variable. Verify with
`git diff 9109261 HEAD --stat` that the only changed paths are under `docs/term1/`.

---

## 0. What must be true before step 1 — and what is not yet true

Read this section first. It separates what exists from what is only *consumable*.

| Material | Exists? | State |
|---|---|---|
| `authority\operational_anchor_store.json` (v2, four public roles) | **no** | `OPERATIONAL_AUTHORITY_PROVISIONING=NOT_AUTHORIZED`. The interface can consume it; provisioning it is a separate authorization. |
| `authority\operational_anchor_commitment.json` | **no** | same gate |
| `authority\trust_anchor.json` (the **approval**) | **no** | same gate. It must be protected storage **beside the store**: `load_trust_anchor` verifies it under the store's own custodian (R4/F04). An approval in a caller-writable directory is refused as `approval_without_protected_store`. |
| `authority\review_trust_reference.json` (the **independent review reference**) | **no** | Produced by step 8's authorized transfer. Shape: `schema_version=term1.a2.review-trust-reference/v1`, `record_digest`, `anchor_commitment_sha256`, `reviewer_id`, `authorization_id`, `established_at_utc`, `transfer=OWNER_AUTHORIZED_OFFLINE_TRANSFER`. Protected storage under the same custodian. |
| `secrets\producer_hmac.key` (custodian custody) | **no** | owner custody; never leaves it |
| `secrets\review_private.key` (**reviewer** custody) | **no** | reviewer custody. The custodian never reads it, and the reviewer is never given the producer key. |
| `secrets\issuance_private.key` (issuance custody) | **no** | separate role |
| `consumption\` (the APPROVED state dir) | **no** | must be named by the approval (`state_dir`) |
| the ratified original artifact | **not accessed** | `ORIGINAL_ARTIFACT_ACCESS=NOT_AUTHORIZED` |

The interface is able to consume all of the above. **That is not the same as provisioning
being complete**, and this document does not call it complete.

---

## 1. Verification-only readiness (mutates nothing)

```powershell
# ---- 0. the one candidate. Stop if either value differs. ------------------
$EXPECTED_HEAD = "9109261e85cc320e8d374c0d27aa6f547d66a4e5"
$EXPECTED_TREE = "8f29d1e14226df6dfb793efcbdf8ebc6b80959f3"

cd "<the isolated checkout>"
git rev-parse HEAD                 # must equal $EXPECTED_HEAD
git rev-parse 'HEAD^{tree}'        # must equal $EXPECTED_TREE
git status --porcelain -uno        # MUST print nothing; a dirty worktree is refused
                                   # by verify_running_source, by design

# ---- the bootstrap. NOT a bare `python -m`, and NOT a rebuild. -----------
# The reviewed code must be imported from THIS checkout, by an interpreter that
# already exists. `--source-root` is how every phase is told which tree is
# "the running source"; the isolated checkout is that tree.
$PY      = "E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe"
$SOURCE  = "<absolute path of the isolated checkout>"
$WORK    = "E:\CAI-A2-Native-Work"
$AUTH    = "$WORK\authority"
$SESSION = "$WORK\session.json"

# runtime identity: fixed, not rebuilt
& $PY -c "import sys, cryptography; print(sys.version); print(cryptography.__version__)"
#   must print 3.12.9 and 50.0.2
& $PY -c "from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey; print('ED25519_IMPORT=PASS')"
# This proves the import. It signs nothing and reads no key.

# ---- read-only readiness ------------------------------------------------
# ---- the ISOLATED bootstrap (R5 §9). Not bare `-m`, and no source edits. -----
#  -I  isolated mode: no PYTHONPATH, no user site, no cwd on sys.path
#  -B  no bytecode written into the reviewed tree (keeps `git status` clean)
#  the checkout is injected as argv[1], so the reviewed tree is the running source
$BOOT = 'import sys; sys.path.insert(0, sys.argv.pop(1)); from term1_ai_worker.operational_interface import main; raise SystemExit(main())'
function Phase { param([string[]]$PhaseArgs)
  & $PY -I -B -c $BOOT $SOURCE @PhaseArgs
}
# `$SOURCE` must be ABSOLUTE: -I does not put the cwd on sys.path.
if (-not [System.IO.Path]::IsPathRooted($SOURCE)) { throw "SOURCE must be absolute" }

Phase readiness `
     --root $AUTH --session $SESSION --trust-anchor "$AUTH\trust_anchor.json" `
     --state-dir "$WORK\consumption" --source-root $SOURCE
# Expect: mutations=none; authority_provisioning=NOT_AUTHORIZED;
#         original_artifact_access=NOT_AUTHORIZED; phases = all TEN
#         (readiness, authority, install, authorize, execute, review-prepare,
#          review, review-accept, issue, verify)
```

Read-only readiness is the only step in this document that can run today.

---

## 2. Custodian — authority, then install (two processes)

```powershell
Phase authority `
     --root $AUTH --session $SESSION --trust-anchor "$AUTH\trust_anchor.json" `
     --state-dir "$WORK\consumption" --source-root $SOURCE
# Expect exit 0. A refusal names the field: commit / tree / commitment / deployment /
# fields / approval_without_protected_store. The last one means the approval is not
# beside the store, and is a real finding, not a reason to move the check.

Phase install `
     --root $AUTH --session $SESSION --trust-anchor "$AUTH\trust_anchor.json" `
     --producer-key "$WORK\secrets\producer_hmac.key" `
     --state-dir "$WORK\consumption" --source-root $SOURCE
# Expect exit 0, installed=true, test_only=false.
# The MAC context is built in THIS process. The next process builds its own again.
```

---

## 3. Custodian — authorize the ratified artifact (**the first gate**)

This needs the artifact's six sibling bytes. If `ORIGINAL_ARTIFACT_ACCESS` is not
separately authorized, **stop here**.

```powershell
Phase authorize `
     --root $AUTH --session $SESSION --trust-anchor "$AUTH\trust_anchor.json" `
     --authorization "$WORK\authorization.json" `
     --captured-dir "$WORK\captured" `
     --producer-key "$WORK\secrets\producer_hmac.key" `
     --state-dir "$WORK\consumption" --source-root $SOURCE
# Expect exit 0 with authorization_id + lane, or a refusal naming the failed gate.
```

---

## 4. Custodian — ONE native execution, run once

`ORIGINAL_ARTIFACT_EXECUTION=NOT_AUTHORIZED` in this checkpoint. When that separate
authorization is issued it is exactly this command, once. It consumes the single-use grant.

```powershell
Phase execute `
     --root $AUTH --session $SESSION --trust-anchor "$AUTH\trust_anchor.json" `
     --captured-dir "$WORK\captured" `
     --producer-key "$WORK\secrets\producer_hmac.key" `
     --state-dir "$WORK\consumption" --source-root $SOURCE `
     --worker-python $PY --workspace $WORK --worker-account ".\cai-a1-stage-worker"
# The worker password is read from the console (or one stdin line). It is refused in
# argv and is never written to the session.
```

---

## 5. Custodian — artifact authentication, then review preparation

Artifact authentication is the *content* check; preparation is the *handoff* check.
They are separate, and the second one is where the producer key is used.

```powershell
# 5a. artifact authentication is part of `authorize`'s contract and is re-derived by
#     `load_result_package`. Nothing is run here; it is listed to keep the split visible.

# 5b. review preparation. CUSTODIAN custody: producer key + session.
Phase review-prepare `
     --root $AUTH --session $SESSION --trust-anchor "$AUTH\trust_anchor.json" `
     --producer-key "$WORK\secrets\producer_hmac.key" `
     --state-dir "$WORK\consumption" --source-root $SOURCE `
     --output "$WORK\handoff\review_package.json" `
     --expectation-output "$WORK\handoff\review_expectation.json"
# Expect exit 0 with handoff_authenticated=true, terminal_state_reconciled=true,
# reviewer_needs_producer_key=false, signed=false.
#
# It re-establishes the operational context, authenticates the ACTUAL result with the
# producer-keyed identity, reconciles the durable terminal decision in `consumption\`
# against the handoff, and writes two closed documents:
#   review_package.json     -- the record + public facts; NO producer-keyed identity
#   review_expectation.json -- record_digest, anchor_commitment_sha256, reviewer_id,
#                              authorization_id; nothing else
```

---

## 6. Independently approved trust reference (the reviewer's own anchor)

Two documents that agree with each other prove only that one author wrote both. The
reviewer therefore verifies against a **third** reference, established independently of
the package, by an explicit transfer.

```powershell
# The transfer happens OUTSIDE this interface: the reviewer's custodian receives
# `record_digest` (printed by 5b and matched against the packet's published value) on a
# channel that is not the package, and writes:
#   $AUTH\review_trust_reference.json
# with transfer = "OWNER_AUTHORIZED_OFFLINE_TRANSFER".
#
# Anything else is refused: a missing reference (review_trust_reference_absent), a
# reference naming another route (reference_transfer), a reference off the approved
# anchor commitment (review_reference_not_approved), or one that is not protected
# storage. The reviewer must NOT compare two unverified copies of the same MAC, and the
# expectation is not a reference -- it is a second document from the same preparation.
```

The route is deliberately manual and therefore **executable but not automatic**. That is
the honest state: this is an authenticated offline transfer with named custody, not an
online protocol. If Central wants an automatic transfer it needs its own authorization.

R5 adds the exact operator procedure for this transfer, with the reconciliation each party
performs: `docs/term1/TERM1_A2_OPR01R5_INDEPENDENT_REFERENCE_PROCEDURE_20261202.md`.

---

## 7. Independent reviewer — verify and sign (separate process, separate role)

The reviewer's process is given **no session, no state dir, no producer key**. It starts
with no installed boundary, so it cannot call `operational_mac_key()` at all.

```powershell
# REVIEWER custody. A different Windows identity from the custodian.
Phase review `
     --root $AUTH --trust-anchor "$AUTH\trust_anchor.json" `
     --input "$WORK\handoff\review_package.json" `
     --expectation "$WORK\handoff\review_expectation.json" `
     --reviewer-key "$REVIEWER_SECRETS\review_private.key" `
     --reviewer-id "<approved reviewer>" `
     --output "$REVIEWER_OUT\review.json" --source-root $SOURCE
# Expect exit 0 with signature_verified=true, producer_secret_held=false,
# record_digest = the preparation's digest, review_digest = the signed document's digest.
```

What the reviewer checks, in order: public authority (no producer secret); the independent
reference is protected storage and names its transfer route; the expectation equals that
reference; the package digest equals both; the record re-hashes to it; the record's
internal identity/sibling/marker/custody fields agree with the package; commit, tree,
deployment, owner, reviewer and authorization match the approved authority; the reviewer's
own key is the approved review role. Only then does it sign the existing `REVIEW_FIELDS`
document with Ed25519.

---

## 8. Custodian — review acceptance (its own process)

```powershell
# CUSTODIAN custody again: producer key + session.
Phase review-accept `
     --root $AUTH --session $SESSION --trust-anchor "$AUTH\trust_anchor.json" `
     --producer-key "$WORK\secrets\producer_hmac.key" `
     --state-dir "$WORK\consumption" --source-root $SOURCE `
     --input "$WORK\returned\review.json" `
     --output "$WORK\handoff\review_package.json" `
     --expectation "$WORK\handoff\review_expectation.json"
# Expect exit 0 with signature_verified=true, review_accepted=true,
# accepted_by=CUSTODIAN, verification_key=APPROVED_REVIEW_PUBLIC_KEY.
#
# It re-establishes its own context, re-authenticates the original preparation and the
# completed execution, verifies the returned signature against the APPROVED review public
# key in the verified store, checks the exact record digest and every binding, and only
# then records `review` under the custodian MAC. A refusal here records NOTHING.
```

The reviewer's process wrote none of this. It needed no write access to the
custodian's MAC-authenticated session, and it held no producer secret.

---

## 9. Issuance (**separate authorization**) and verification

```powershell
Phase issue `
     --root $AUTH --session $SESSION --trust-anchor "$AUTH\trust_anchor.json" `
     --input "$WORK\returned\review.json" `
     --issuance-key "$ISSUANCE_SECRETS\issuance_private.key" `
     --producer-key "$WORK\secrets\producer_hmac.key" `
     --state-dir "$WORK\consumption" --source-root $SOURCE `
     --output "$WORK\issued.json"

Phase verify `
     --root $AUTH --session $SESSION --trust-anchor "$AUTH\trust_anchor.json" `
     --input "$WORK\issued.json" `
     --issuance-key "$ISSUANCE_SECRETS\issuance_private.key" `
     --producer-key "$WORK\secrets\producer_hmac.key" `
     --state-dir "$WORK\consumption" --source-root $SOURCE
# `issue` requires `review` (which only `review-accept` writes) and then `authorize` for
# issuance. `GENUINE_EVIDENCE_ISSUANCE=NOT_AUTHORIZED` in this checkpoint.
#
# PATH CONTRACT (R5 §9). `verify --input` is exactly `issue --output`:
#     ISSUED = "$WORK\issued.json"      (single variable, used by BOTH calls)
# A different path is not a smaller mistake -- `verify` reconstructs its expectations from
# the issued envelope, so verifying a copied or renamed file verifies a different document.
# Set once, never retyped:
$ISSUED = "$WORK\issued.json"
#   Phase issue  ... --output "$ISSUED"
#   Phase verify ... --input  "$ISSUED"
```

---

## 10. What this procedure does NOT establish

* It has **not** been executed. `REAL_A2=NOT_RUN`.
* No operational, genuine, review or issuance key exists or was generated by R4.
* The isolated-checkout bootstrap makes "the running source" the reviewed tree. It does
  **not** make the store native, and it does not substitute for `install`.
* The review reference transfer is **manual by design**. Its custody is named; it is not
  authenticated by a protocol, and this document does not claim it is.
* Step 3 is still the genuine blocker: without the ratified artifact's sibling bytes,
  `authorize` refuses, and nothing after it can run.

**Stop for Central review.**
