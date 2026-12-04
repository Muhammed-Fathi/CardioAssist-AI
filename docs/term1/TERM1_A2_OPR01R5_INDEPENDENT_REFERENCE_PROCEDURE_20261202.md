# OPR-01-R5/F03 — Operator procedure for the independent review trust reference

**Status:** `INDEPENDENT_REFERENCE_PROCEDURE=PREPARED`, `EXECUTED=NO`.
Nothing here has been run. It is the procedure only, and it provisions nothing.

Central's condition: a manual offline transfer is a reasonable bounded mechanism, but
`transfer=OWNER_AUTHORIZED_OFFLINE_TRANSFER` is a **route declaration, not proof**. This
document supplies the proof obligation and the exact operator actions that discharge it.

---

## 1. What the reference is, and what it is not

`authority\review_trust_reference.json` is the **third** document in the handoff. It is the
only one the reviewer trusts without having been produced by the party whose work it
judges.

* It is **not** the package. A digest copied out of the document being judged proves only
  that one author wrote both — the property Central asked to remove.
* It is **not** the expectation. The expectation is a second document from the same
  preparation, and two copies of one author's statement are one statement.
* It **is** an independently established statement about the run, written by the operator's
  custody, carried to the reviewer's custody by a route the operator declares and the
  reviewer checks, and bound to the whole reviewer-relevant evidence set.

### What it binds (12 fields, plus one digest over them)

```
record_digest              the record the reviewer will sign
anchor_commitment_sha256   the approved authority commitment
reviewer_id                the approved review role
authorization_id           the execution authorization
artifact_identity          the original artifact identity
deployment_id              the approved deployment
reference_status           the reference-evidence status of the run
custody                    the custody class of the record
completion_decision        the mandatory terminal decision (must be COMMITTED)
observation_classes        the provenance of each observation
sibling_sha256s            the artifact sibling digests
marker_sha256              the authority marker
evidence_sha256            SHA-256 over the twelve above, in canonical order
```

The reviewer re-derives `evidence_sha256` itself (`review_evidence_digest`) and refuses a
reference whose stated value does not match its own contents. It then requires the package
AND the record inside the package to agree with every bound field. So a package that
reclassifies an observation, swaps the artifact identity, names another deployment, or
downgrades the decision is refused — whichever of the two documents was edited.

---

## 2. Two-party custody: what each party must be able to show

| step | party | custody | must be able to show |
|---|---|---|---|
| 1 | **custodian** | producer key, session, approved state dir | the preparation succeeded and printed `record_digest`, `package_path`, `expectation_path`, `terminal_disposition` |
| 2 | **operator** | the approval (`trust_anchor.json`) | the approved commitment and the approved artifact identity, read from the approval — **not** from the package |
| 3 | **operator** | the transfer channel | the digest that arrived on the channel equals the digest printed in step 1 |
| 4 | **operator** | write access to `authority\` | the reference file, written under the store's custodian, containing the twelve bound fields |
| 5 | **reviewer** | reviewer key only | the reference it read is protected storage, names the authorized route, and its `evidence_sha256` re-derives |

Steps 2–4 are the **transfer**. They are executed by a party that holds the approval and
does not hold the producer key, which is what makes the statement independent: the
custodian states a digest, the operator states what the digest is *for* from its own
approved material, and the reviewer checks the two agree.

### The independence claim, stated at its true strength

This is **not** cryptographic proof of a physical transfer. It is:

* a **named custody chain** — each step names the party, the custody it uses, and the
  artifact it handles;
* a **two-source check** on the one fact that decides everything (the record digest): the
  custodian produces it, the operator receives it on a channel that is not the package,
  and the reviewer compares both against its own re-derivation;
* a **closed, protected, route-named** document — so an ad-hoc copy, a hand-written
  reference, or one naming another route is refused rather than silently accepted.

What it does **not** prove: that the human at step 3 is not the same human as the
custodian, or that the channel was not read. Both are organizational properties, and the
procedure names them instead of claiming a signature that does not exist. **If Central
wants non-repudiation, that needs an approved signing role for the operator — which is the
authority-schema stop in §3 of the round, not something to improvise here.**

---

## 3. Exact operator procedure

```powershell
$PY     = "E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe"
$SOURCE = "<absolute path of the verified isolated checkout>"
$WORK   = "E:\CAI-A2-Native-Work"
$AUTH   = "$WORK\authority"
$BOOT   = 'import sys; sys.path.insert(0, sys.argv.pop(1)); from term1_ai_worker.operational_interface import main; raise SystemExit(main())'
function Phase { param([string[]]$PhaseArgs) & $PY -I -B -c $BOOT $SOURCE @PhaseArgs }

# ---- 2.1 the custodian's preparation prints the digest ----------------------
Phase review-prepare `
      --root $AUTH --trust-anchor "$AUTH\trust_anchor.json" `
      --session "$WORK\session.json" --state-dir "$WORK\consumption" `
      --producer-key "$WORK\secrets\producer_hmac.key" --source-root $SOURCE `
      --output "$WORK\handoff\review_package.json" `
      --expectation-output "$WORK\handoff\review_expectation.json"
# Expect exit 0 and record on: record_digest, package_path, expectation_path,
# terminal_disposition = COMMITTED_EXECUTED_CONSUMED.
# A refusal here names a real gate. STOP: do not write a reference for a run that did not
# commit, was not recorded executed, is still reserved, or is not consumed.

$DIGEST = '<record_digest printed by the custodian, transcribed by the OPERATOR>'

# ---- 2.2 the OPERATOR re-reads the approved facts from the APPROVAL ----------
# Not from the package. This is the independence of the reference.
$ANCHOR  = Get-Content "$AUTH\trust_anchor.json" -Raw | ConvertFrom-Json
$PACKAGE = Get-Content "$WORK\handoff\review_package.json" -Raw | ConvertFrom-Json

# the digest the custodian announced must be the digest the operator holds
if ($DIGEST -ne $PACKAGE.record_digest) { throw "transferred digest is not the package record" }
# the approved commitment must be the one the approval names -- not the package's
if ($PACKAGE.anchor_commitment_sha256 -ne $ANCHOR.expected_anchor_commitment_sha256) {
    throw "package is not bound to the approved commitment" }
# the approved artifact identity must be the one the approval names
if (($PACKAGE.artifact_identity | ConvertTo-Json -Compress) -ne
    ($ANCHOR.artifact_identity  | ConvertTo-Json -Compress)) {
    throw "package artifact identity is not the approved one" }
# the mandatory disposition the preparation reported
if ($PACKAGE.completion_decision -ne 'COMMITTED') { throw "not a committed run" }
if ($PACKAGE.custody -notin @('NATIVE','SIMULATED_CAPTURE_BYTES')) { throw "custody" }

# ---- 2.3 build the reference in the OPERATOR's custody ----------------------
# The twelve bound fields come from the package -- which is correct, because step 2.2 has
# already checked them against the APPROVAL. evidence_sha256 is computed, never copied.
$REF = [ordered]@{
  schema_version           = 'term1.a2.review-trust-reference/v1'
  record_digest            = $DIGEST
  anchor_commitment_sha256 = $ANCHOR.expected_anchor_commitment_sha256
  reviewer_id              = $ANCHOR.reviewer_id
  authorization_id         = $PACKAGE.authorization_id
  established_at_utc       = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
  transfer                 = 'OWNER_AUTHORIZED_OFFLINE_TRANSFER'
  artifact_identity        = $ANCHOR.artifact_identity
  deployment_id            = $ANCHOR.deployment_id
  reference_status         = $PACKAGE.reference_status
  custody                  = $PACKAGE.custody
  completion_decision      = $PACKAGE.completion_decision
  observation_classes      = $PACKAGE.observation_classes
  sibling_sha256s          = $PACKAGE.sibling_sha256s
  marker_sha256            = $PACKAGE.marker_sha256
}

# ---- 2.4 evidence_sha256, computed by the ACCEPTED function ----------------
# Never hand-computed: a second implementation of the digest is a second contract.
$CANON = "import json,sys;sys.path.insert(0,sys.argv[1]);from term1_ai_worker import operational_interface as i;print(i.review_evidence_digest(json.load(open(sys.argv[2],encoding='utf-8'))))"
$REF | ConvertTo-Json -Depth 6 | Set-Content "$WORK\handoff\reference.pending.json" -Encoding utf8
$REF.evidence_sha256 = (& $PY -I -B -c $CANON $SOURCE "$WORK\handoff\reference.pending.json").Trim()
$REF | ConvertTo-Json -Depth 6 | Set-Content "$AUTH\review_trust_reference.json" -Encoding utf8
Remove-Item "$WORK\handoff\reference.pending.json"

# ---- 2.5 record the custody chain (operator's evidence, not the interface's) -
# One line per step, kept WITH the run's evidence folder:
#   2.1 custodian: pid, exit, record_digest, terminal_disposition
#   2.2 operator : approval SHA-256, channel used, time the digest was received
#   2.4 operator : reference SHA-256, evidence_sha256
# This is what makes "the transfer happened" auditable later.
```

---

## 4. What the reviewer does with it (no new machinery)

`review` already enforces every step, and R5 adds the evidence binding:

1. `load_trust_anchor` + `reopen_public_authority` — public authority, protected approval;
2. `_review_trust_reference` — the file exists, is CLOSED, is protected storage under the
   store's custodian, names `OWNER_AUTHORIZED_OFFLINE_TRANSFER`, and its `evidence_sha256`
   re-derives from its own contents;
3. the expectation equals the reference (digest, reviewer, authorization);
4. the package digest equals both, and the record re-hashes to it;
5. **new in R5** — the package and the record agree with every bound field:
   artifact identity, deployment, reference status, custody, completion decision,
   observation provenance, sibling digests, marker;
6. the reviewer's own key is the approved review role; then it signs.

Refusals by name: `review_trust_reference_absent`, `reference_transfer`,
`reference_evidence_digest`, `reference_artifact_identity`, `reference_deployment_id`,
`reference_reference_status`, `reference_custody`, `reference_completion_decision`,
`reference_observation_classes`, `reference_sibling_sha256s`, `reference_marker_sha256`,
`reference_record_artifact_identity`, `reference_record_custody`,
`reference_record_siblings`, `reference_record_marker`, `package_authorization`.

---

## 5. What is still absent

| item | state |
|---|---|
| an approved signing role for the operator | **ABSENT** — would be an authority-schema change; stop and propose |
| the reference file itself | **ABSENT** — written only by this procedure, after a genuine preparation |
| cryptographic proof of transfer | **NOT CLAIMED** — the custody chain is organizational |
| the genuine run this reference would describe | `REAL_A2=NOT_RUN` |

**Stop for Central review.**
