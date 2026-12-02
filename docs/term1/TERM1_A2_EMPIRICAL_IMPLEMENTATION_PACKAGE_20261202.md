# Term-1 A2 — empirical compatibility: IMPLEMENTATION PACKAGE for owner ratification

**Status: PACKAGE ONLY — NOT RATIFIED, NOT ISSUED, NOT OPERATIONAL.**
This document specifies what must exist and who must decide, for the separately
ratified empirical compatibility route. Nothing here creates a key, issues an
authorization, reconstructs historical evidence, or executes the owner's artifact.

Governance carried verbatim: `HISTORICAL_ADMISSION=CLOSED`,
`HISTORICAL_PROVENANCE=UNRESOLVED`, `MARKER_PROVENANCE=UNRESOLVED`,
`HISTORICAL_PRODUCER_VERSIONS=UNPROVEN`, `HISTORICAL_REPRODUCIBILITY=UNPROVEN`,
`LEGACY_EVIDENCE_ISSUANCE=CLOSED`, `A2=NOT_RUN`, `A3=B=NOT_AUTHORIZED`,
`CLINICAL_USE_AUTHORIZED=False`, `SERVING_ELIGIBILITY=RESEARCH_ONLY`.

Related: `TERM1_A1_EMPIRICAL_A2_ALTERNATIVE_PROPOSED.md` (proposal),
`TERM1_A1_EMPIRICAL_RATIFICATION_DRAFT.md` (draft grant text + evidence schema +
local trust decision), `term1_ai_worker/empirical_authorization.py` (accepted
parsers/validators), `term1_ai_worker/a2_seam.py` (the mechanism this package
would instantiate).

---

## 0. What the three non-empty ratification strings do and do not do

The tokens already in the repository —
`VERIFY-TERM1-A2-REAL-CLEVELAND-BUNDLE-V1`,
`RATIFY-TERM1-A2-EMPIRICAL-EVIDENCE-ISSUANCE-V1`,
`AUTHORIZE-TERM1-A2-EMPIRICAL-COMPATIBILITY-V1` — are **proposed wording and
local constants**. They are:

* **not** a signature, **not** an authorization, **not** evidence;
* **not** able to authorize deserialization of any artifact;
* accepted by the code only as *documents to be verified*, never as a gate that a
  string alone can open (the seam's grant is Ed25519-signed by a trusted key and
  bound to the captured bytes; a matching string with no valid signature refuses
  with `authorization_key_untrusted`).

Therefore: **three non-empty strings ≠ authority to deserialize.** Authority
requires the four signed artefacts in §2, produced by the two independent roles in
§3, under the key separation in §5, inside the validity rules in §6.

---

## 1. Scope of the authorization being requested

| Item | Value |
| --- | --- |
| Artifact (one, exact) | `cai_real_cleveland_d047_20261027T070610Z_deffa577` |
| Manifest SHA-256 | `089f931be27be67606b9d2622beea54208976f1743a70909029619f50a6e5d4a` |
| Source SHA-256 | `a74b7efa387bc9d108d7d0115d831fe9b414b29ae7124f331b622b4efa0427c8` |
| Model / version | `cai_real_da-a2_da_a2_resting_v1` / `0.2.0` |
| Protocol | `CAI-D047-CLEVELAND-EXPLORATORY-V1` |
| Panel | `da_a2_resting_v1` v1.0.0, contract `c18ad4cd…57b8` |
| Siblings | exactly the six named files, per-file size + SHA-256 |
| Runtime | Python 3.12.9, numpy 1.26.4, scipy 1.15.3, scikit-learn 1.6.1, joblib 1.4.2, threadpoolctl 3.6.0 |
| Permitted effect | owner-local verification of *observed behaviour* in that exact runtime, on fabricated fixtures, with no persistence and no publication |

Explicitly **outside** the requested scope: proving historical producer versions,
reproducing the historical run, establishing clinical validity, A3, B, any
activation, any database write, any publication.

---

## 2. Required artefacts (the four signatures)

An implementation may not run until all four exist and verify.

### 2.1 `term1.a2.seam-execution-authorization/v1` — trusted execution authorization

Signed (Ed25519) by the **authorization authority**; consumed by
`a2_seam.verify_authorization`. Closed field set (already enforced):

```
schema_version, route, commit, tree, deployment_id, owner_id, reviewer_id,
issued_at_utc, not_before_utc, expires_at_utc, high_water_seq, lane,
identity{10 keys + marker_sha256}, sibling_sha256s{6}, key_id, signature_b64
```

Verification already implemented, in this order, before any byte is interpreted:
schema + lane equality with the authenticated snapshot; route equality with the
route under review; `commit`/`tree`/`deployment_id` equality with the reviewed
boundary (not with the artifact); `high_water_seq` strictly greater than the
durable high-water mark (rollback protection); inside `[not_before, expires)`;
owner ≠ reviewer and owner not in the excluded-owner set (no self-authorization);
`identity` and the six `sibling_sha256s` **equal to the snapshot's authenticated
values**; key id + signature verified with the caller-supplied trust anchor.

> Consequence to ratify: the grant must be produced **after** the exact capture it
> authorizes, because it embeds the capture's identity and six digests. A grant
> cannot be prepared in advance from a manifest copy.

### 2.2 Trusted authorization authority (public key + policy)

* The Ed25519 **public** key configured as the trust anchor for
  `route="historical_admission"`, with its key id
  (`sha256(public_key_bytes)`), owner, and validity window.
* A signed policy record stating: who may issue, which deployments are valid, the
  durable high-water mechanism, and the revocation source of truth.
* **Independence is structural:** the anchor must not be the artifact producer HMAC
  key (which authenticates the manifest), must not live in the bundle, and must not
  be derivable from anything inside the capture.

### 2.3 Evidence issuance authority

* A distinct key (Ed25519 or HMAC per ratified design) whose **only** permitted use
  is signing `term1.a2.empirical-evidence/v1` envelopes
  (`build_evidence_envelope` / `parse_evidence_envelope` already exist and are
  reused unchanged).
* Issuance policy: an evidence record may be signed **only** when
  (a) a verified execution authorization exists for this exact capture,
  (b) the record's measured fields satisfy every boolean requirement,
  (c) `runtime_versions` equals the pins, (d) `verdict == "PASS"` and the literal
  fields are exactly `UNPROVEN`/`UNPROVEN`/`NOT_ASSESSED`/`NONE`.
* The issuance authority must never be able to widen the execution authorization,
  and the execution authority must never be able to sign evidence.

### 2.4 Independent review record

A signed record by the **reviewer** (≠ owner) containing: commit/tree reviewed, the
artifact identity and six digests reviewed, the deployment reviewed, the exact
test lane and results reviewed, and an explicit statement that the evidence
schema and the four-way key separation were verified. Its digest is the
`review_record_sha256` field already present in the evidence schema.

---

## 3. Roles

| Role | May sign | Must not |
| --- | --- | --- |
| Owner | evidence review acknowledgement, owner-local run invocation | sign its own execution authorization or evidence |
| Reviewer (independent) | review record (§2.4) | be the same identity as the owner |
| Authorization authority | execution authorization (§2.1) | touch the artifact, sign evidence |
| Evidence issuance authority | evidence envelope (§2.3) | issue without a verified authorization |

Owner ≠ reviewer is already enforced in code (`authorization_invalid`).

---

## 4. Deployment / commit binding

The grant binds a **40-hex commit**, a **40-hex tree** and a `deployment_id`.
The seam refuses (`authorization_invalid`) unless the caller passes exactly those
values as the reviewed boundary — which must be the values *of the code that runs*,
not of the code that was read. Required at run time:

1. `git rev-parse HEAD` and `git rev-parse HEAD^{tree}` of the executing checkout
   equal `commit` and `tree` (this must be measured by the operator and recorded in
   the review record; the record must show the exact commands and output).
2. `deployment_id` resolves to a single, documented local deployment (host + account
   + directory), which is the same one where native custody was established.
3. An uncommitted or differently-deployed checkout refuses.

---

## 5. Key separation (four keys, four purposes)

| # | Key | Purpose | Storage | Never used for |
| --- | --- | --- | --- | --- |
| 1 | Producer HMAC key | authenticates `manifest.json` (`local_producer_attestation`) | producer-side private location | authorization, evidence |
| 2 | Authorization key (Ed25519) | signs execution authorization | authorization authority only | evidence, manifest |
| 3 | Evidence issuance key | signs evidence envelopes | issuance authority only | authorization, manifest |
| 4 | Custody/ACL identity | native capture + ACL enforcement | Windows account/ACL, not a file | any signing |

Requirements: no key material in the repository, in logs, in the workspace or in
any record; `key_id` in each record is a digest, never the key; the producer key
must not be able to forge an authorization even though it can forge a manifest.

---

## 6. Validity, expiry, revocation, rollback protection

* **Fixed window, no online freshness:** the grant carries `not_before_utc` and
  `expires_at_utc`; the seam refuses outside it (`authorization_expired`). The
  previously proposed 300-second freshness protocol remains **not ratified**; an
  offline signed validity interval requires explicit central/owner review, which
  this package requests but does not assume.
* **Rollback protection:** a durable, append-only high-water mark of consumed
  `high_water_seq` values, custodied with clock-rollback detection. The seam refuses
  `high_water_seq <= high_water` (`authorization_stale`). Consuming a grant must
  advance the mark atomically.
* **Revocation:** a local, atomically applied revocation list naming `key_id` or
  `authorization_id`; a revoked grant refuses even inside its window. A remote or
  offline revocation is unknown until materialized locally — this limitation must be
  stated in the evidence record's review, not hidden.
* **Compromise response:** rotate the affected key, bump the high-water mark, and
  re-issue; previously issued evidence remains bound to the compromised `key_id`
  and must be treated as suspect, never silently re-signed.

---

## 7. Native custody evidence (the requirement the sandbox cannot satisfy)

All of the following must come from the owner's Windows environment and be captured
**before** the load, as one transaction with the byte capture (never a post-load
hash):

1. `WindowsBundleCapture` session on the bundle under the trusted root: handle
   pinning, private ACLs, no reparse points/symlinks/hardlinks, single volume.
2. A **two-account** continuous custody demonstration: the unprivileged account runs
   the load; a second account cannot replace bytes between capture and load, and
   cannot open the capture.
3. Marker present, `QUARANTINED_DO_NOT_TRUST.json` absent, and the marker's pinned
   digest bound by the signed grant (not by a caller argument — the seam takes no
   `expected_marker_sha256` parameter).
4. The refusal set: reparse/ACL/hardlink/volume violations, substituted sibling,
   incomplete inventory, wrong key, tampered marker.

Custody class in the record must read `NATIVE_HANDLE_PINNED`. A run that falls back
to `SIMULATED_CAPTURE_BYTES` is explicitly **not** native evidence.

---

## 8. Sanitized execution evidence + independent verification

The record produced by `a2_seam.run_seam` already carries, all **measured**:
one deserialization, one loader invocation, absence of the unbound descriptor path
(so no pathname fallback), runtime measured by `measure_runtime()` (never declared),
warnings-strict scope, worker identity/manifest/six-sibling continuity
(`verify_worker_continuity`, also usable across a process boundary), the accepted
scientific battery on the executed model (32-coalition additivity, calibration
check, SHAP sum check, LIME status, repeatability), and an empty cleanup report
(zero files written, no database, no lingering process, buffers released).

Two verification layers:

* `verify_record_digest(record)` — a third party recomputes the digest over
  state/effect/custody/lane/governance/execution, so relabelling (e.g. calling a
  synthetic run `historical_artifact`, or claiming `NATIVE` custody) is detectable;
* `empirical_authorization.parse_empirical_evidence_record` — the accepted strict
  schema (`term1.a2.empirical-evidence/v1`) remains the issuance format; the seam's
  record is mapped into it by the issuance authority, never by the caller.

Sanitization (asserted): no key material, no path-like strings, no background rows,
no patient records, no raw model bytes, no calibration coefficients.

---

## 9. The exact sequence an approved implementation would run

1. Deploy the reviewed commit; verify `HEAD`/tree/deployment match the grant.
2. Establish native custody; capture the exact bytes in one transaction with marker
   and ACL evidence.
3. `build_trusted_snapshot(...)` — authenticate with the **producer** key, bind
   identity/source/panel/six siblings, freeze.
4. Produce the execution authorization **from that capture's identity** by the
   authorization authority; verify it with the trusted anchor, inside the window,
   above the high-water mark.
5. Measure runtime; require exact pins (off-pin refuses unless the operator takes
   the explicit technical-only downgrade, which can never be issued as evidence).
6. One byte-only deserialization in the isolated worker; warnings as errors,
   including `InconsistentVersionWarning`.
7. Accepted scientific battery, repeatability/missingness and refusal controls.
8. Cleanup; `verify_record_digest`; map to `term1.a2.empirical-evidence/v1`.
9. Issuance authority signs the envelope **only if** every requirement holds.
10. Stop. A pass is limited to the artifact, runtime and fixtures tested.

---

## 10. Open items that require an explicit owner / central decision

| # | Decision needed | Why it cannot be assumed |
| --- | --- | --- |
| D1 | Ratify an **offline signed validity interval** (replacing the unratified 300 s freshness) | enables replay within the window; needs the high-water custodian named |
| D2 | Name the **high-water custodian** and the rollback-detection mechanism | rollback protection is otherwise theoretical |
| D3 | Approve **four-way key separation** and the key id scheme | prevents producer compromise from becoming authorization |
| D4 | Approve the **revocation** procedure and its known blind spot (offline grants) | must be stated in the review, not discovered later |
| D5 | Approve that the **grant is issued after capture** (it embeds the six digests) | changes the issuance workflow |
| D6 | Ratify `reference_status` handling when no authenticated historical reference outputs exist | absence must be recorded, never fabricated |
| D7 | Confirm the **marker digest is bound by the grant**, not by a caller argument | marker is unsigned; this is the only custody-free way to bind it |
| D8 | Accept that **native custody evidence must be produced by the owner on Windows** | the sandbox cannot produce it; a simulated run is not evidence |
| D9 | Decide whether the accepted **synthetic-eligibility refusal** at the evaluator's step 8 is relaxed for the empirical route, or whether the seam's independent decision procedure (as implemented: pinned marker, identity, six siblings, lane) is ratified in its place | the accepted boundary refuses synthetic-eligibility violations by design; the seam refuses historical lanes unconditionally. Reconciling these two is a *policy* decision, not a code defect |

**Nothing in this package authorizes A2 execution.** `run_seam` with
`route="historical_admission"` on a historical snapshot refuses
`historical_loading_not_ratified` today, and must continue to do so until D1–D9 are
decided and an implementation is separately reviewed.
