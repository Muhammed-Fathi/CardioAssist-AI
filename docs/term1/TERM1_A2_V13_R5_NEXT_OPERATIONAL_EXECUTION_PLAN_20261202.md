# TERM1 A2 — V13-R5 NEXT OPERATIONAL EXECUTION PLAN

**Status:** PREPARED, NOT EXECUTED — every command below requires separate authorization
**Branch:** `arena/b7a7d9ec-cardioassist-ai`
**Prepared against:** `3f141524935dfa8d321b21e7d32acdb9ded0d029` (tree `9988487c…`)
**Date:** 2026-12-02

```
NEXT_OPERATIONAL_PLAN=PREPARED_OR_EXPLICIT_BLOCKER
REAL_A2=NOT_RUN
OPERATIONAL_AUTHORITY_PROVISIONING=NOT_AUTHORIZED
ORIGINAL_ARTIFACT_ACCESS=NOT_AUTHORIZED
ORIGINAL_ARTIFACT_EXECUTION=NOT_AUTHORIZED
GENUINE_EVIDENCE_ISSUANCE=NOT_AUTHORIZED
```

This plan is a *preparation*. Nothing in it has been run. No key was generated, no private
material was read, and no operational entry point was invoked.

---

## 0. How to read this plan

Ten **separate** gates. Each has its own authorization, its own acceptance criteria and its
own stop condition. They are deliberately **not** combined into one command: a single
"do everything" invocation is precisely the thing that would make an operational failure
indistinguishable from an operational success.

| gate | what it establishes | authorization |
|---|---|---|
| G0 | read-only environment and evidence verification | **needs Central authorization** (read-only, but touches operational material) |
| G1 | operational authority provisioning | **needs Central authorization** |
| G2 | independent trust-anchor and identity verification | **needs Central authorization** |
| G3 | original artifact authorization | **needs Central authorization** |
| G4 | ONE genuine protected native execution | **needs Central authorization — the irreversible one** |
| G5 | mandatory execution-evidence validation | follows G4 automatically; reported, not re-run |
| G6 | independent review | **needs the REVIEWER's own authorization** |
| G7 | genuine evidence issuance | **needs Central authorization** |
| G8 | final A2 audit and closure | needs Central review |
| G9 | handoff eligibility for A3 and B | needs Central decision |

**G4 is the point of no return.** It consumes the authorization permanently, whether it
succeeds or fails. Never run G4 twice against the same state directory.

---

## 1. Gate G0 — read-only owner-local verification

**Authorization required:** Central (read-only, but it inspects operational paths).

### Inputs

* the accepted checkout at `E:\CardioAssist-A2-V13R5-3f14152`, clean;
* the existing runtime `E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe`;
* the existing external workspace `E:\CAI-A2-Native-Work`;
* the existing restricted account `.\cai-a1-stage-worker`;
* the original bundle directory (read-only access).

### Commands

```powershell
Set-Location -LiteralPath "E:\CardioAssist-A2-V13R5-3f14152"
$Runtime = "E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe"

# 1. the checkout is the accepted executable
git rev-parse HEAD                 # 3f141524935dfa8d321b21e7d32acdb9ded0d029
git rev-parse "HEAD^{tree}"        # 9988487cc869244d5c32dc926168ed0eb87453b0
git status --porcelain             # must print nothing

# 2. the runtime's measured pins are the accepted pins (NO mutation, NO credential)
& $Runtime -I -B -c "import sys,json;sys.path.insert(0,sys.argv.pop(1));from term1_ai_worker import empirical_candidate as c;print(json.dumps({'expected':c.expected_runtime(),'measured':c.measured_runtime()},indent=2,sort_keys=True))" (Get-Location).Path

# 3. the artifact identity is the authorized one, and the LIVE panel contract agrees
#    (verify_original_artifact recomputes the compiled panel digest and the feature order,
#     so panel drift is caught here rather than at execution time)
& $Runtime -I -B -c "import sys,json;sys.path.insert(0,sys.argv.pop(1));from term1_ai_worker import empirical_candidate as c;c.verify_original_artifact(c.ORIGINAL_ARTIFACT);print(json.dumps({'authorized':c.ORIGINAL_ARTIFACT,'feature_order':list(c.original_feature_order()),'panel_contract_live':c.panel_contract_digest()},indent=2,sort_keys=True))" (Get-Location).Path

# 4. no operational authority exists yet -- this is the honest starting state
& $Runtime -I -B -c "import sys,json;sys.path.insert(0,sys.argv.pop(1));from term1_ai_worker import empirical_candidate as c;print(json.dumps(c.genuine_authorities_absent()))" (Get-Location).Path

# 5. the artifact's own digests, computed from the bytes (read-only)
Get-ChildItem -LiteralPath "<bundle dir>" -File -Recurse | Get-FileHash -Algorithm SHA256
```

### Outputs

A recorded JSON of: checkout identity, measured pins, `ORIGINAL_ARTIFACT`, the computed
bundle digests, and `genuine_authorities_absent() == {"operational_boundary": True}`.

### Acceptance criteria

* HEAD and tree equal the accepted identity, tree clean;
* measured pins equal the six accepted pins exactly;
* the bundle's manifest, source and panel-contract digests equal `ORIGINAL_ARTIFACT`;
* `operational_boundary` is still absent.

### Stop conditions

* any pin mismatch → the runtime is not the qualified one; stop, do not substitute;
* any bundle digest mismatch → **stop**: the artifact presented is not the authorized one,
  and the constant must not be relaxed;
* the tree is dirty → stop; the executable identity is part of the evidence.

---

## 2. Gate G1 — operational authority provisioning

**Authorization required:** Central. This gate creates key material; it must be performed
offline and must not be photographed, pasted or transmitted.

> **A real blocker sits inside this gate.** See the readiness audit §9: there is no
> production path that installs a verified boundary into `OPERATIONAL_BOUNDARY`. Steps
> G1.5–G1.6 below describe the *intended* sequence; the final installation step is
> **BLOCKED** pending a Central-approved bounded correction. Do not work around it by
> assigning the module global — that is explicitly forbidden and establishes nothing.

### Inputs

* the reviewer's identity and **their** Ed25519 public key, generated on the reviewer's own
  machine (never by the owner);
* the owner's execution-authorization Ed25519 key pair, generated offline;
* the issuance Ed25519 key pair, generated in **issuance** custody (not the owner's login
  session);
* the **existing** producer HMAC key from the original bundle custody — **do not
  regenerate, do not replace**;
* a protected directory for the two anchor files, readable only by the custodian SID.

### Commands (offline; key generation is the owner's act, not a program's)

```powershell
# G1.1 -- confirm the starting state (nothing exists)
# G1.2 -- generate the three Ed25519 role keys IN THEIR OWN CUSTODIES, offline.
#         This plan does not supply a command that writes private keys, on purpose:
#         the generation method is the custodian's, and the private halves never leave.
#         Record ONLY the three public keys.
# G1.3 -- locate the existing producer HMAC key (do NOT regenerate it)
# G1.4 -- write the two protected anchor files
$AuthorityRoot = "$env:LOCALAPPDATA\CAI-A2-OperationalAuthority"   # example; owner chooses

#   operational_anchor_store.json        domain = "OPERATIONAL"
#     schema_version, deployment_id, owner_id, reviewer_id, artifact_identity,
#     execution_authorization_public, evidence_issuance_public, review_public
#
#   operational_anchor_commitment.json   domain = "OPERATIONAL"
#     schema_version, anchor_store_sha256, deployment_id, owner_id, reviewer_id,
#     artifact_identity, committed_at_utc

# G1.5 -- compute the commitment digest over the CANONICAL store, then write the commitment
& $Runtime -I -B -c "import sys,json;sys.path.insert(0,sys.argv.pop(1));from term1_ai_worker import empirical_authority as a;from pathlib import Path;print(a.commitment_digest(a.load_anchor_store(Path(sys.argv[1]))))" (Get-Location).Path $Store

# G1.6 -- load and verify (native ACL check happens here; refuses off Windows)
& $Runtime -I -B -c "import sys;sys.path.insert(0,sys.argv.pop(1));from term1_ai_worker import empirical_authority as a;from pathlib import Path;auth=a.load_operational_authority(root=Path(sys.argv[1]));print(auth.anchor_commitment_sha256);print(auth.deployment_id,auth.owner_id,auth.reviewer_id)" (Get-Location).Path $AuthorityRoot

# G1.7 -- install the boundary from the verified authority (producer key from custody)
#         >>> SUPERSEDED (OPR-01/F01). The installer exists now, it takes a ROOT PATH
#         >>> (never an authority object), and it assigns no module global:
#
#   & $Runtime -I -B -m term1_ai_worker.operational_interface install `
#       --root $AuthorityRoot --producer-key $ProducerKeyFile `
#       --state-dir $ConsumptionState --session $SessionFile
#
#   ... after `... operational_interface authority --root $AuthorityRoot`, which is
#   G1.6's load-and-verify expressed as the F06 phase. See the OPR-01 packet §6.
```

### Outputs

`load_operational_authority` returning an authority whose `anchor_commitment_sha256`
equals `commitment_digest(store)`, and — once E5 is resolved — a boundary installed such
that `genuine_authorities_absent()` reports `{"operational_boundary": False}`.

### Acceptance criteria

* the store hashes to the commitment (checked by the loader, not by eye);
* owner ≠ reviewer;
* the three role keys are pairwise distinct (`role_digests()`);
* the ACL check passes with only the custodian SID holding access to both files;
* the boundary, once installed, is `test_only=False` and carries the commitment digest.

### Stop conditions

* `operational_anchor_commitment_mismatch` → the commitment does not describe the store;
* `operational_roles_not_separated` → owner and reviewer are the same, or two keys share
  material;
* `operational_authority_requires_native_host` → you are not on the owner's Windows host;
* `operational_storage_access_policy_unverified` → the ACLs are wrong; fix the ACLs, never
  the code;
* **`operational_boundary` still absent after G1.6 → stop and report E5. Do not patch the
  global.**

---

## 3. Gate G2 — independent trust-anchor and identity verification

**Authorization required:** Central.

This gate is deliberately separate from G1: it re-verifies the same material **from the
other side**, and it is the gate the reviewer can attest independently.

### Inputs

* the two protected files from G1;
* the reviewer's public key, received over a channel the owner did not control;
* the owner's own identity claim.

### Commands

```powershell
# G2.1 -- re-load and print only PUBLIC facts
& $Runtime -I -B -c "import sys,json;sys.path.insert(0,sys.argv.pop(1));from term1_ai_worker import empirical_authority as a;from pathlib import Path;auth=a.load_operational_authority(root=Path(sys.argv[1]));print(json.dumps(auth.public_keys(),sort_keys=True,indent=2))" (Get-Location).Path $AuthorityRoot

# G2.2 -- the documented threat model, quoted so it is not forgotten
& $Runtime -I -B -c "import sys,json;sys.path.insert(0,sys.argv.pop(1));from term1_ai_worker import empirical_authority as a;print(json.dumps(a.limitations(),indent=2,sort_keys=True))" (Get-Location).Path
```

### Acceptance criteria

* the reviewer's public key in the store is the key the reviewer independently confirms;
* owner id ≠ reviewer id;
* the limitations are acknowledged in writing by the owner and the reviewer
  (`ANTI_SUBSTITUTION_NOT_ANTI_COMPROMISE`, no remote freshness, restore can resurrect a
  consumed id).

### Stop conditions

* the reviewer cannot confirm the key → stop; a key nobody can vouch for is not an anchor;
* the reviewer and owner are the same natural person → stop.

---

## 4. Gate G3 — original artifact authorization

**Authorization required:** Central. **This gate does not execute the artifact.**

### Inputs

* the ratified policy document, signed with the **review** key;
* the signed eligibility registry entry for exactly this artifact;
* the reference disposition decision;
* the high-water position and the consumption state.

### Commands

```powershell
# G3.1 -- validate the policy shape and its bound (<= 24 h, owner != reviewer)
& $Runtime -I -B -c "import sys,json;sys.path.insert(0,sys.argv.pop(1));from term1_ai_worker import empirical_candidate as c;print(json.dumps(c.validate_policy(json.load(open(sys.argv[2]))),sort_keys=True))" (Get-Location).Path $PolicyPath

# G3.2 -- verify the signed execution grant against the boundary BEFORE any reservation
#         (the refusal code here is the moment to stop)
# G3.3 -- assert the authorization is neither consumed, reserved nor revoked,
#         and that the high-water sequence is strictly greater than the recorded mark
```

### Acceptance criteria

* policy: exact key set, valid interval, `owner_id != reviewer_id`, reference disposition
  coupled correctly, attestation present;
* registry entry: signed by the review role, naming this artifact identity, bundle,
  manifest, source, panel contract, policy digest and code/deployment identity;
* the grant verifies against the boundary;
* the authorization id is virgin and the high-water sequence advances.

### Stop conditions

* `empirical_policy_not_ratified` / `_malformed` / `_expired` / `_digest_mismatch`;
* `empirical_registry_untrusted`;
* `empirical_authorization_already_consumed` / `_revoked` / `_expired`;
* `empirical_high_water_regressed`;
* the reference disposition is undecided → do **not** fabricate a reference digest to
  satisfy the schema; use `NOT_AVAILABLE` with a null digest.

---

## 5. Gate G4 — ONE genuine protected native execution

**Authorization required:** Central, granted **once**, for one attempt. This is
irreversible: the authorization is consumed whether the attempt succeeds or fails.

### Inputs

* everything from G0–G3, verified in this session;
* the custodian's credential, typed at a non-echoing prompt (never argv, never the
  environment);
* the protected consumption state directory from G1.

### Commands

There is **no production CLI for this route** (audit §0 finding 1), so G4 is driven through
the library entry point. The invocation below is the *intended* shape; it must not be run
until E5 is resolved and Central authorizes the attempt.

```powershell
# G4.0 -- the pre-conditions, re-checked in the same session
#         genuine_authorities_absent() must now report operational_boundary = False
#         (i.e. a boundary IS installed), and the high-water must be the expected value.

# G4.1 -- ONE invocation of the one genuine orchestrator.
#
#         *** SUPERSEDED BY OPR-01/F04 — DO NOT RUN THIS STEP AS WRITTEN. ***
#
#         This plan named `run_empirical_verification` as the genuine path. It is NOT:
#         it calls `run_worker_leg`, which runs the worker IN PROCESS (no restricted
#         logon, no Job Object, no protected report transport), and it completes with
#         `state.complete(...)` instead of the ledger's CompletionSite, so there is no
#         mandatory-evidence-before-terminal-decision ordering.
#
#         The genuine entry is `run_native_empirical_verification` (empirical_runner.py),
#         which `run_empirical_verification` now REFUSES to stand in for when an
#         operational boundary is present. The owner does not call either directly any
#         more: the F06 interface's `execute` phase does, exactly once per authorization.
#         See TERM1_A2_OPR01_OPERATIONAL_READINESS_CORRECTION_20261202.md sections 4-6.
```

### The one-attempt discipline

* Exactly one invocation. No retry loop, no `for` loop, no "just in case" second run.
* If it refuses, the authorization is **burned** — that is the designed outcome. A retry
  requires a **new** authorization with a **higher** high-water sequence, granted by a new
  Central decision, not by re-running this gate.
* The credential is typed at the prompt. It never appears in argv, the environment, a log,
  a report or this plan.

### Outputs

An `EmpiricalRunResult` whose intermediate record has `qualification == "PINS_MATCH"` and
`custody == "NATIVE_HANDLE_PINNED"`, and a durable ledger entry.

### Acceptance criteria

* `identity_separation`: distinct SIDs and PIDs, worker not admin/system/elevated;
* `stage_protection`: all twelve clauses, including the custodian-only DACL and the
  worker's read-only effective access;
* `worker_execution`: `created_suspended`, `job_bound_before_resume`,
  `descendants_terminated_verified`, `active_job_processes_remaining == 0`;
* `resource_and_cleanup`: `open_handles_remaining == 0`, `run_root_removed_verified`,
  `cleanup_ok`;
* completion: `COMMITTED`, `executor_ran: true`, `evidence_validated: true`, `consistent`;
* `ATOMICITY = NOT_CLAIMED`.

### Stop conditions

Every one of these leaves the authorization spent and the attempt over:

* any signature, anchor or binding failure;
* off-pin runtime, or custody not native;
* `cleanup_verified` not `True`;
* more than one deserialization observed;
* any refusal code where a PASS was expected;
* `worker_process_nonzero_exit` or `worker_containment_unverified`.

---

## 6. Gate G5 — mandatory execution-evidence validation

**Authorization required:** none beyond G4; this gate only *reads*.

### Inputs

* the intermediate record from G4;
* its digest.

### Commands

```powershell
# G5.1 -- verify the completed run against the boundary and the record
#         (verify_completed_run) and confirm the mandatory evidence phases were reached
# G5.2 -- re-read the durable ledger and confirm the entry is COMMITTED with
#         executor_ran=true and evidence_validated=true
```

### Acceptance criteria

* the mandatory evidence phases (`report_identity_verified`, `custody_declared`,
  `execution_declaration_built`) are all present in the ledger entry;
* `verify_completed_run` passes;
* the record digest is recorded, because **the reviewer signs exactly this**.

### Stop conditions

* a mandatory phase missing → the ledger says BURNED; the attempt is over, and it cannot be
  reviewed as genuine.

---

## 7. Gate G6 — independent review

**Authorization required:** the **reviewer's**, in the reviewer's own environment. The
owner cannot perform this gate, and must not.

### Inputs

* the intermediate record and its digest (transferred to the reviewer over a channel the
  owner does not control);
* the reviewer's private key.

### Commands (on the reviewer's machine, against the reviewer's own checkout)

```powershell
# G6.1 -- the REVIEWER signs the completed record.
#         review_completed_run refuses a technical-only record and a non-native custody,
#         so this step IS the independent judgement.
```

### Acceptance criteria

* the review is over the **completed** record, after the results exist;
* `qualification == "PINS_MATCH"` and `custody == NATIVE_HANDLE_PINNED`;
* the reviewer's signature verifies against `boundary.review_public`;
* the reviewer states, in writing, that they are independent of the owner.

### Stop conditions

* `NOT_ISSUABLE_TECHNICAL_ONLY` → the record is not reviewable as genuine; stop;
* `NOT_ISSUABLE_NATIVE_OBSERVATIONS_ABSENT` → no native custody; stop;
* the reviewer declines, or cannot verify the record → stop. There is no substitute
  reviewer and no self-review.

---

## 8. Gate G7 — genuine evidence issuance

**Authorization required:** Central, granted separately from G4.

### Inputs

* the verified intermediate record (G5);
* the independent review (G6);
* the issuance private key, from **issuance** custody;
* the verified boundary;
* the consumption state, for the last revocation re-read.

### Commands

```powershell
# G7.1 -- issue, with the authority's own evidence-issuance key
#         (_verify_issuance_key_identity refuses a caller-selected secret)
# G7.2 -- verify with the SAME function an independent operator uses
#         (verify_issued_genuine_evidence)
# G7.3 -- confirm the genuine root is registered from VERIFIED material
#         (is_registered_genuine_root -- consults _VERIFIED_ROOTS, never _GENUINE_ROOTS)
# G7.4 -- re-check revocation immediately before and after issuance
```

### Acceptance criteria

* `_verify_issuance_key_identity` passes: the supplied key is the authority's evidence
  role key, proven by deriving the public half;
* the envelope is signed in the accepted format with **nothing appended outside the MAC**;
* the supplemental document is separate, versioned, MAC'd and names the envelope digest;
* `verify_issued_genuine_evidence` passes;
* `is_registered_genuine_root(root) is True`;
* the authorization was not revoked between review and issuance.

### Stop conditions

* `issuance_key_identity_mismatch` / `issuance_key_not_a_signing_key`;
* `issuance_domain_is_fabricated` → a fabricated document cannot be issued as genuine;
* `issuance_revocation_state_absent` → revocation checking is not optional;
* `verify_issued_genuine_evidence` fails → nothing is issued; a MAC that verifies is still
  not proof of execution, which is why the ledger and the review are re-read.

---

## 9. Gate G8 — final A2 audit and closure

**Authorization required:** Central review.

### Inputs

Everything produced by G0–G7, plus the preserved evidence set.

### Acceptance criteria

* the evidence chain is complete and each link verifies independently;
* the ledger shows exactly one terminal decision for the genuine authorization;
* the reviewer's independence is documented;
* the limitations are recorded, not glossed (`ANTI_SUBSTITUTION_NOT_ANTI_COMPROMISE`,
  restore-resurrection, no remote freshness);
* the claim is restricted to **this exact artifact, this exact runtime, this exact
  session** — not clinical validity, not serving eligibility, not reproducibility, not
  historical producer versions, not historical admission.

### Stop conditions

* any link unverifiable → the audit does not close;
* any claim broader than the above appears anywhere → the audit does not close.

---

## 10. Gate G9 — handoff eligibility for A3 and B

**Authorization required:** Central decision. Nothing here is automatic.

| item | state |
|---|---|
| A3 | `HOLD` — requires an accepted A2 envelope |
| B | `HOLD` — requires A3's own decision |
| C3 | `HOLD` |
| MERGE | `HOLD` |

A3 and B are **not** unlocked by a passing A2. They are unlocked by Central, on their own
criteria, after reviewing the A2 closure.

---

## 11. Which gates need a separate Central authorization

| gate | authorization |
|---|---|
| G0 read-only verification | **YES** — inspects operational paths |
| G1 authority provisioning | **YES** — creates key material |
| G2 anchor/identity verification | **YES** |
| G3 artifact authorization | **YES** |
| G4 genuine execution | **YES — and it is one-shot and irreversible** |
| G5 evidence validation | no (read-only, follows G4) |
| G6 independent review | **YES — from the reviewer**, not from Central |
| G7 genuine issuance | **YES** |
| G8 audit closure | Central review |
| G9 handoff | Central decision |

No gate may be merged with another. No gate may be skipped.

---

## 12. What this plan refuses to do

* It does not generate operational keys, and it contains no command that writes private key
  material.
* It does not read, print, transmit or request any private key, password, original model
  byte or raw sensitive artifact.
* It does not ask the owner to paste a credential into any channel — the only credential
  path is the non-echoing prompt at G4.
* It does not propose assigning `OPERATIONAL_BOUNDARY` by hand, editing source, or
  disabling a guard.
* It does not combine the gates into one command.
* It does not describe any contract-ready mechanism as provisioned authority.

---

## 13. Prepared state

```
NEXT_OPERATIONAL_PLAN=PREPARED
GATES_PREPARED=10
GATES_EXECUTED=0
KEYS_GENERATED=NONE
PRIVATE_MATERIAL_ACCESSED=NONE
OPERATIONAL_ENTRY_POINTS_INVOKED=NONE

BLOCKER_BEFORE_G1_INSTALL=NONE   (OPR-01/F01 implemented the installer: sealed ledger,
                                 root-path input, no module global, no object parameter.
                                 What remains is the owner's act, not a code gap.)

REAL_A2=NOT_RUN
OPERATIONAL_AUTHORITY_PROVISIONING=NOT_AUTHORIZED
ORIGINAL_ARTIFACT_ACCESS=NOT_AUTHORIZED
ORIGINAL_ARTIFACT_EXECUTION=NOT_AUTHORIZED
GENUINE_EVIDENCE_ISSUANCE=NOT_AUTHORIZED
HISTORICAL_ADMISSION=CLOSED
A3=HOLD  B=HOLD  C3=HOLD  MERGE=HOLD
```
