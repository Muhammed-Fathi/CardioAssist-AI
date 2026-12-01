# Term 1 A1.2-R2 — Contemporary admission DESIGN for the one bounded historical bundle (design only; not executed; not ratified; not an authorization)

- **Status:** `CONTEMPORARY_ADMISSION=DESIGN_COMMISSIONED` — **design and independent design review only**. This document is the single commissioned design. It is not a grant, not an A2 procedure, not a merge, and not an authorization to access, copy, open, hash beyond what §2 permits, deserialize, or execute anything historical. **Historical artifact admission remains `CLOSED` in every environment; every gate in `term1_ai_worker/verify_local_bundle.py` is unmodified and remains so.**
- **Date:** 2026-12-01 (UTC) · **Branch:** `arena/86a17d3f-cardioassist-ai` · **Stage:** A1.2-R2 of the Candidate-A checkpoint (A1 accepted for synthetic scope only; A2/A3/B not authorized)
- **Owner decision of record:** `TERM1_A1_2_R2_CONTEMPORARY_ADMISSION_OWNER_DECISION.md` §5 (`DESIGN_COMMISSIONED`, 2026-12-01; design-phase authorization only; ratification and any execution explicitly reserved to the owner)
- **Acceptance context:** `TERM1_A1_2_R4_NATIVE_SYNTHETIC_ACCEPTANCE.md` — the native synthetic scope for the pipeline components reused here is ACCEPTED; acceptance of synthetic verification does **not** admit anything real.
- **Governance:** `HISTORICAL_ADMISSION=CLOSED` · `HISTORICAL_MARKER_PROVENANCE=UNRESOLVED` · `HISTORICAL_PRODUCER_VERSIONS=UNPROVEN` · `HISTORICAL_REPRODUCIBILITY=UNPROVEN` · `A2=NOT_RUN` · `A3=NOT_AUTHORIZED` · `B=NOT_AUTHORIZED` · `C3=READINESS_ONLY`
- **One-file rule in this design:** **one** admission path, built **only** from existing reviewed components (§3). No second verification architecture is proposed, sketched, or implied anywhere below. Where a required capability exists only as a PROPOSED (unratified) contract, this design names the contract as a review artifact, never as a ratified mechanism.

---

## 0. Mandatory statement carried by every record produced under this design

> `historical provenance: UNRESOLVED`
>
> Everything any execution under this design can establish is a **present-day fact** about the
> captured bytes as they exist on the verification date. It establishes **nothing** about the
> 2026-10 production run that originally produced them: not producer identity, not producer version,
> not marker validity, not reproducibility, not clinical validity, not fitness for any use.

Any record, log line, verdict, README, notebook entry, commit message or publication that cannot carry this statement is out of scope of this design and must fail closed. A contemporary admission path that can emit a record without this statement fails its own acceptance review (binding property 5 of the owner decision).

## 1. Scope, non-goals, standing invariants

In scope (design only): the complete, ordered design for a future, separately granted **contemporary admission** of exactly one artifact — bundle directory `cai_real_cleveland_d047_20261027T070610Z_deffa577` — based solely on present-day, independently verifiable, authenticated evidence.

Out of scope, unconditionally, forever unless separately and explicitly granted by the owner:

- A3, B, any merge, any migration, any ORM change, any database connection, any `inference_result` access, any persistence, any patient-visible display, any clinical deployment claim.
- Historical marker provenance discovery (never reopened).
- Relifting any production gate in `verify_local_bundle.py` (`producer_compatibility_unproven`, `deserialization_custody_unproven`, `verified_byte_loader_not_implemented`).
- Creating, synthesizing, reconstructing or "recovering" the producer signing key, or any historical private key.
- Retraining, evaluation-on-new-data, substitution of the model, or any UCI-412/dataset work.

Standing invariants carried from the owner decision and A1.x reviews (restated because the design must fail closed on any of them):

1. `HISTORICAL_MARKER_PROVENANCE=UNRESOLVED` in this document, in every record it generates, and in every publication derived from it.
2. `HISTORICAL_PRODUCER_VERSIONS=UNPROVEN` · `HISTORICAL_REPRODUCIBILITY=UNPROVEN`.
3. No historical artifact is accessed, and nothing historical is deserialized, under the design-phase authorization. Execution — even a single dry-run — requires a further, explicit owner grant (§12).
4. Owner retains final ratification; Central Engineering is the independent reviewer; Arena/Arena 2 are not reviewers and not access points.
5. Linux-sandbox evidence (Python 3.11.2) is a separate evidence class from owner-native Windows evidence (Python 3.12.9) and can never substitute for it.
6. Warnings are errors **before** any deserialization scope is entered; the `InconsistentVersionWarning` tripwire is preserved.

## 2. The one artifact and its present-day identity binding

**Artifact under design (the only one):** directory `cai_real_cleveland_d047_20261027T070610Z_deffa577`, the D-047 Cleveland bundle: model `cai_real_da-a2_da_a2_resting_v1` v0.2.0 (L2 logistic regression); protocol `CAI-D047-CLEVELAND-EXPLORATORY-V1`; execution profile `CLEVELAND_D047_FROZEN_V1`; panel `da_a2_resting_v1` v1.0.0 (contract sha `c18ad4cd2cf08f6fefb2e340573760da7000bc1d8eb4ad38783b873c018e57b8`); features age/sex/cp/trestbps/restecg; serving `RESEARCH_ONLY`; `clinical_use_authorized=false`.

**Manifest identity literals (the expected values a future execution must reproduce; independently verified into the reviewed documents, never re-derived by trusting the bundle alone):**

- `manifest_sha256` = `089f931be27be67606b9d2622beea54208976f1743a70909029619f50a6e5d4a`
- `source_sha256` = `a74b7efa387bc9d108d7d0115d831fe9b414b29ae7124f331b622b4efa0427c8`
- the six sibling digests pinned by the manifest's `files` table (model.joblib, preprocessing.json, calibration.json, shap_background.json, evaluation_summary.json, protocol.md), together with exact `size_bytes`, as recorded in the A1.2 capture/authentication implementations.

**Present-day authentication (what "authentication" means here, exactly):**

1. The captured byte inventory of the six siblings + manifest + acceptance marker is hashed on the execution machine; every digest and size must equal the independently recorded expected values above. Any mismatch ⇒ refuse (`artifact_identity_mismatch`), record, stop.
2. The manifest's authenticated identity — model id/version, protocol, execution profile, panel id/version/contract sha — is verified **before any loader is entered** (the `manifest_identity_mismatch` seam), reusing `captured_bundle.verify_captured_bytes` semantics verbatim.
3. The exact pinned runtime that may ever be present is `CANDIDATE_PINS` (Python 3.12.9 · numpy 1.26.4 · scipy 1.15.3 · scikit-learn 1.6.1 · joblib 1.4.2 · threadpoolctl 3.6.0), verified by `exact_runtime_pins` with exact six-key equality — no inference, no fallback, no "close enough".
4. The directory name is binding: anything other than `cai_real_cleveland_d047_20261027T070610Z_deffa577` in the expected location is a refusal, not a warning.

None of this establishes anything about 2026-10. It establishes: **these exact bytes, authenticated today, under this custody, under these pins.** That is the entire evidentiary ceiling of this design.

## 3. Reuse map — existing reviewed components only (no second architecture)

| Design stage | Reused component (reviewed at the cited stage) | Status |
|---|---|---|
| Byte capture (handle-pinned, no path reopen) | `term1_ai_worker/windows_bundle_capture.py` (A1.1-R2 accepted) | reused |
| Snapshot bounds (caps, immutable-byte inventory, planted-sentinel fast path, unknown inventory refusal) | `term1_ai_worker/captured_bundle.py::snapshot_captured`, `MAX_FILE=64 MiB`, `MAX_TOTAL=128 MiB` (A1.2-R2/R3/R4 verified) | reused |
| Manifest/HMAC authentication + six-sibling digest + size + marker parse + `require_quarantine_free` | `captured_bundle.verify_captured_bytes` with `hmac-sha256-local-producer-v1` | reused |
| Manifest identity verified before load | `manifest_identity_mismatch` seam in `conditional_historical.py` | reused |
| Exact runtime pins | `empirical_compatibility.exact_runtime_pins` / `CANDIDATE_PINS` | reused |
| Warnings-strict scope before any loader invocation | `warnings_strict_scope` (incl. `InconsistentVersionWarning`) | reused |
| Source→stage byte-stable handoff | `verify_stage_handoff` (never reopens a path) | reused |
| Two-account NTFS protected custody + Job-Object containment | `windows_protected_staging.py`, `windows_custody.py`, `windows_stage_security.py` (A1.1-R2 accepted, unmodified) | reused |
| Numerical oracle | `independent_checks.verify_numerics` — 32-coalition permutation Shapley / LinearSHAP cross-check, raw + calibrated log-odds, TOLERANCE 1e-7, background in-memory only | reused |
| Fixture verification + missingness + repeatability | `synthetic_verification.verify_fixed_synthetic_fixtures` | reused |
| LIME registered-policy projection + CERTIFIED/WITHHELD | `lime_wire.project_lime` + `backend/app/term1_c2/lime_evidence.py` (POLICY_SHA256 `910e574f0a5a2abc68d0c5ccd37ff011d088ad787ba55bc2e00a4894d41f6e61`) | reused |
| Scientific wire projection | `scientific_wire.project_scientific` | reused |
| Authorization/evidence strict parsers + unconditional historical issuance refusal + envelope round-trip | `empirical_authorization.py` (`term1.a2.empirical-authorization/v1`, `term1.a2.empirical-evidence/v1`) | reused as PROPOSED review contracts |
| Disabled IPC harness (synthetic only) | `term1_ai_worker/synthetic_ipc_harness.py` (A1.3) | reused |
| Production gates | `verify_local_bundle.py` | **unmodified; admission CLOSED** |

Any step below that cannot be implemented purely by binding these components fails the design and returns to the owner; it is never implemented by analogy, approximation, or "temporary" new code.

## 4. Original producer HMAC verification — a present-day fact, bounded in words

`verify_captured_bytes` authenticates the captured inventory against HMAC-SHA256 over the manifest and marker payloads under the key id `hmac-sha256-local-producer-v1`. Under this design:

1. The HMAC check is performed **only** if the owner-local producer key material already exists in owner custody from the 2026-10 production context, accessed **read-only**, in the two-account boundary, never copied, never logged, never printed, never echoed by any tooling.
2. **If the producer key is not found in owner-local custody: refuse (`producer_key_not_in_owner_custody`). No substitute, no reconstruction, no new key, no test key. STOP and return to the owner.**
3. A passing HMAC check establishes only: *the captured bytes are exactly the bytes that were produced by whatever entity held this key at capture time*. It does **not** establish who that entity was, when, or under what versions. The check is recorded with the literal phrase `producer_authentication: KEY_CUSTODY_MATCHES_CAPTURED_BYTES` and never as "producer verified".
4. Failure of the HMAC check ⇒ refuse (`producer_hmac_mismatch`), record, stop. There is no downgrade to "unverified but present" admission.
5. Test-only HMAC keys used by the synthetic suite must never be usable here; the authenticated key id is carried in the record and must be the recorded producer key id, not a fixture id.

## 5. Historical marker consistency — consistency is not provenance

The `POST_RUN_ACCEPTANCE.json`-class marker is handled exclusively as:

1. **Consistency checks (all must hold or refuse):** marker parses under the accepted schema; `accepted_for_loading is True`; `bundle_acceptance/v1`; directory-name binding; source-SHA binding; the marker digest equals the expected marker digest recorded in independently reviewed evidence (`expected_marker_sha256`) — never a digest learned from the marker itself; `require_quarantine_free` holds.
2. **Explicit non-claims.** Passing these checks proves marker↔bytes internal consistency **as of today**. It does **not** prove the marker was produced by the 2026-10 run, that it is the original acceptance marker, or that any producer-side claim in it is true. The marker's digest pins bytes; it cannot resurrect history.
3. **Mandatory UNRESOLVED field.** Every record emitted by any execution carries `marker_provenance: UNRESOLVED` as a required field; a missing field is a contract violation and a refusal.
4. No step of this design reads, edits, replaces, re-signs or "repairs" any marker field. Marker bytes are authenticated, never altered.

## 6. Exact runtime compatibility

1. The only interpreter that may enter any deserialization scope is the Python **3.12.9** candidate at `C:\Program Files\CardioAssist-A1-Python3129\python.exe` on the owner workstation, with `pip check` clean.
2. `exact_runtime_pins` must evaluate to exact six-key equality with `CANDIDATE_PINS` for **every** execution, verified before the warnings-strict scope is entered, and re-verified after scope exit (defense in depth, as in the R3 `runtime_pin_mismatch` seam).
3. Linux 3.11.2 and any other interpreter are refused (`runtime_pin_mismatch` / `wrong_interpreter`), never "adapted".
4. `pip check` output is recorded verbatim in the execution record; partial or missing output is a refusal.

## 7. Continuous protected custody through the actual deserialization boundary

1. **Custody** is the accepted A1.1-R2 implementation, unmodified: handle-pinned capture; two NTFS accounts (custodian operator vs unprivileged stage worker); protected directories with private ACLs; Job-Object containment; no path reopening at any stage; complete cleanup verified. Linux emulation of custody is **not** custody.
2. **Handoff:** `verify_stage_handoff` source↔stage exact-byte comparison + marker pin; the loading boundary consumes captured bytes by handle, never by pathname.
3. **The actual deserialization boundary is `ai/inference.py::from_verified_synthetic_bytes` in this codebase and it is NOT continuous native custody** — it verifies a path at call time. The design must **not** present it as custody. A future A2 grant must therefore include one of the two explicitly enumerated outcomes (owner chooses at grant time; nothing here pre-selects):
   - **(a)** owner ratifies a bounded, reviewable change that gives the loading seam capture-handle-bound continuous custody (no pathname reopen, custody enforced at deserialization instant, cleanup verified) — a separately reviewed code change, not part of this design; or
   - **(b)** owner accepts, in writing, that execution under this design attests *call-time path verification plus captured-byte verification* and does **not** attest continuous custody at the deserialization instant — recorded as such, verbatim, in every record. This is a weaker, explicitly labelled assurance; it never masquerades as (a).
4. Historical loading remains `CLOSED` now. Lifting `historical_loading_not_ratified` — even by one byte — is not authorized under design phase, and the design does not contain it.
5. Any breach of custody conditions (open handle detectable, ACL drift, descriptor mismatch, quarantine reappears, unexpected process) ⇒ refuse, burn the attempt (`custody_breach`), zero further steps, return to owner.

## 8. Two authorities, separated — authorization vs evidence issuance

1. **Authorization-issuance authority** (may mint `term1.a2.empirical-authorization/v1`) and **evidence-issuance authority** (may mint `term1.a2.empirical-evidence/v1`) are **separate roles, separate keys, separate signature domains**. No key is shared. Any future shared-key proposal requires a written trust-implication justification approved by Central Engineering *in advance*; this design proposes none.
2. **Authorization** binds: execution id, authorization id, exact commit/tree, deployment id, owner + reviewer boundary identities, the six sibling digests, review-record digest, `expected_reference_status` with symmetric digest semantics (no reference dodge, no reference downgrade). It is signed by the authorization key inside the owner-local boundary, after independent review of the exact plan.
3. **Evidence** binds: execution identity, the authorization digest, the six ACTUAL captured digests, the execution-derived report, the review-record digest, the same expected-reference semantics. It is signed by the evidence key, **only after execution completes**, and only from values derived by the execution itself — never from caller-supplied dictionaries.
4. `build_empirical_evidence_record` remains an **unconditional refusal** (`historical_evidence_issuance_closed`) in the reviewed candidate. This design does **not** reopen it. Issuance may be enabled only by an explicit owner ratification of the issuance boundary (§12, gate G4) performed after G3 independent review of the executed procedure — never before.
5. **Valid HMAC is never proof that an execution occurred.** Every verification of an authorization or evidence record establishes syntactic authenticity + binding consistency only. The execution report (not the signature) establishes that execution happened.

## 9. Trusted local provisioning, key lifecycle, revocation, anti-rollback

Provisioning (first time, owner-local, offline, operator-witnessed):

1. Two ed25519/HMAC keypairs (authorization role, evidence role) generated offline on the owner workstation inside the protected custody directory; private keys never leave it; key files ACL-private to the custodian account; no copies, no network destinations, no removable media, no logs.
2. A **high-water ledger** (append-only, owner-local, digest-chained) records every authorization id ever issued. Before any use of any authorization, the executing service checks the ledger: stale/foreign ids are refused; rollback to a prior ledger snapshot is detected by chain-head mismatch (`ledger_rollback_detected`).
3. **Revocation:** emergency revocation = appending a revocation record with monotonic seq + reason code; every subsequent check at seq below the revocation head refuses (`authorization_revoked`). Restored backups cannot resurrect revoked authorizations (revocation is read from the ledger head, not from a key store).
4. **Rotation:** routine rotation = new key id + new ledger epoch; old keys sealed read-only (decrypt-verify only, never sign); rotation itself is an owner-witnessed event with a recorded review-record digest.
5. **Review-record binding:** every authorization names the review-record digest that authorized it; an authorization used without its review record in custody refuses (`review_record_absent`).
6. Destruction: end-of-life destruction of both private keys is a documented, witnessed event; after destruction the role can only refuse.
7. No real key material is created, accessed, read, copied or moved by this design. Provisioning is a future, separately granted act (§12, gate G2).

## 10. Execution-derived, authenticated evidence

If — and only if — gates G1–G4 of §12 have all been granted in order, the evidence record is derived as follows (and as nothing else):

1. The execution produces a bounded execution report (`SyntheticExecutionReport` semantics applied to a historical contemporaneous run, schema `term1.a2.empirical-evidence/v1`): provenance field MUST be the literal produced by the execution path (never `synthetic_fixture` for a historical run, never caller-selected); `source_sha256` MUST be the captured authenticated source digest; report carries `coalitions_evaluated`, exact fixture-inventory verdicts, warnings-scope outcome, custody-breach count (0), wall-clock bound, runtime pin equality verdict, and the mandatory `marker_provenance: UNRESOLVED` field.
2. The report is built by the pipeline from actual outcomes; **caller-built reports are unrepresentable to the issuance seam** (R2-01 boundary).
3. The strict parser (`parse_empirical_evidence_record`) round-trips the record; the envelope binds authorization digest, commit/tree, deployment, six actual sibling digests, review-record digest and `expected_reference_status`; `build_evidence_envelope` signs the parser's output only.
4. The record carries no paths, no keys, no rows, no predictions; ≤ 16,384 bytes; verdict ∈ {`CONTEMPORARY_ADMISSION_VERIFIED`, `REFUSED`} with a reason code from a closed set. **`CONTEMPORARY_ADMISSION_VERIFIED` asserts present-day verification only; it never asserts admission of the historical artifact into any operational path, any clinical use, or any A2/A3 claim.**
5. `CONTEMPORARY_ADMISSION_VERIFIED` does not exist in any current module; it may be introduced only in the ratified execution change, reviewed separately.

## 11. Independent numerical checks, LIME policy, missingness, repeatability, refusals

All reused verbatim from A1.2 (see `TERM1_A1_2_CONDITIONAL_HISTORICAL_BUNDLE_VERIFICATION.md` §3):

1. **32-coalition SHAP oracle** (`verify_numerics`): exactly `coalitions_evaluated == 32`; TOLERANCE 1e-7; raw **and** calibrated log-odds checked; discrepancy reported as a non-negative finite float; background data never persisted.
2. **Exact fixture inventory** (`expected_fixture_inventory`): exactly two `VERIFIED` + two `ABSTAINED_OPTIONAL_FIELD_MISSING`, exact key sets, `repeatable is True`. Any deviation ⇒ `fixture_inventory_mismatch`.
3. **Registered LIME policy only**: `POLICY_SHA256 = 910e574f0a5a2abc68d0c5ccd37ff011d088ad787ba55bc2e00a4894d41f6e61`; CERTIFIED only when every registered fidelity/stability gate passes; otherwise **WITHHELD_QUALITY_NOT_MET** and zero weights are projected (never zeros-as-explanations).
4. **Missingness**: optional `trestbps`/`restecg` missing with recorded `missing_reasons` ⇒ `ABSTAINED_OPTIONAL_FIELD_MISSING`; absent reason ⇒ refusal.
5. **Repeatability**: double prediction; explanations and LIME state sha256 must match exactly; mismatch ⇒ refusal.
6. **Refusal controls** exercised per parser/capture/pins/quarantine/identity/handoff/custody; unconditional refusals are never weakened, stubbed or "fixed" to let a demo pass.

## 12. The future A2 procedure and its gates — exact sequence, exact stop conditions

No step below is authorized by this document. Each gate is an explicit owner act. Stop conditions apply independently to every gate.

- **G1 — Design review (current stage).** Central Engineering reviews THIS design. Rejection ⇒ return to design. No execution is reachable.
- **G2 — Key provisioning grant.** Owner explicitly grants creation of the two roles' key material + ledger, per §9. Absent G2: no key ever exists; design stays dormant.
- **G3 — Execution grant (the nearest thing to "A2").** Owner grants, in writing, execution of exactly the procedure below on the isolated workstation, naming commit/tree, reviewer, date, attempt budget (one), and whether §7(a) or §7(b) applies. Absent G3: nothing historical is ever touched.
- **G4 — Evidence-issuance ratification.** After G3 execution and independent review of the executed record, owner ratifies (or declines) opening the historical evidence-issuance seam with the PROPOSED/UNRATIFIED schemas as-is or amended. Absent G4: `historical_evidence_issuance_closed` stands forever and G3's outcome is recorded out-of-band only.

**G3 execution sequence (fail-closed; one attempt; every step emits a record line):**

1. Preflight: `git fetch`; exact HEAD/tree/ancestry vs the granted commit; worktree clean; `pip check` verbatim; runtime pins exact equality; attest `python -V`. Any deviation ⇒ STOP, `environment_mismatch`.
2. Handle-pinned capture of the artifact inventory; snapshot bounds enforced (`MAX_FILE`/`MAX_TOTAL`, planted-sentinel fast path, unknown inventory refused). ⇒ STOP, record `snapshot_rejected`.
3. Present-day authentication per §2 (digests+sizes exact; identity mapping match **before** loader; directory-name binding). ⇒ STOP, record `authentication_refused`.
4. Producer HMAC per §4 (§4.2 applies if key absent). ⇒ STOP, record refusal.
5. Marker consistency per §5 (digest pinned from reviewed evidence; quarantine free). ⇒ STOP, record refusal.
6. Two-account staged handoff per §7 (source↔stage byte-equal; custody breach counter starts at 0 and must end at 0). ⇒ STOP, record `custody_breach`.
7. Authorization verification per §8.2 (parse; boundary binding; ledger head check; review-record presence; expected-reference symmetric check). ⇒ STOP, record refusal.
8. `warnings_strict_scope` entered; deserialization executed by the execution path only; scope exited. Any warning-as-error ⇒ STOP, record `warning_under_deserialization`.
9. Fixture verification per §11 (numerical oracle; exact inventory; LIME policy; missingness; repeatability). ⇒ STOP, record exact verdict inventory mismatch.
10. Execution report assembled by the pipeline (§10); report HMAC (evidence key) only if G4 has been granted beforehand — otherwise the report is produced out-of-band, unsigned, clearly labelled `UNRATIFIED_ISSUANCE`.
11. Cleanup verified: captured bytes, staged bytes, handles, temp inventory, ACLs restored/removed as applicable; zero remaining processes.
12. Outputs: exactly the §10 record (signed) or the §10 out-of-band aggregate (unsigned), plus the verbatim precondition log. Nothing else is written anywhere.

**Stop conditions that void an attempt outright (no retry without a new G3):** custody breach; any digest/identity mismatch; any warning escaping the strict scope; missing producer key; ledger rollback; revocation found mid-attempt; unknown inventory; any step reaching a path/network/DB/subprocess it was not granted; any output missing the mandatory §0 statement.

## 13. Proposed policy amendments (exact texts, for independent review; NOT applied)

**CA-ADM-01 — verification-document status header.** Replace the current Status field in `docs/term1/TERM1_A1_2_CONDITIONAL_HISTORICAL_BUNDLE_VERIFICATION.md` with:

> `- **Status:** \`A1_2_NATIVE_SYNTHETIC=ACCEPTED\` … A contemporary admission DESIGN (\`TERM1_A1_2_R2_CONTEMPORARY_ADMISSION_DESIGN.md\`) is commissioned (owner, 2026-12-01) and under independent design review; it authorizes nothing. \`HISTORICAL_ADMISSION=CLOSED\`; \`HISTORICAL_MARKER_PROVENANCE=UNRESOLVED\`.`

(The acceptance-side status line was already updated additively in the A1.2-R4 acceptance publication; this amendment completes the design pointer. Applied only on review approval.)

**CA-ADM-02 — mandatory UNRESOLVED clause for all future records.** Add to `docs/term1/TERM1_A1_EMPIRICAL_RATIFICATION_DRAFT.md` (or its successor) a binding clause:

> Every record produced by any contemporary admission or A2 procedure under this repository must carry \`historical provenance: UNRESOLVED\` and \`marker_provenance: UNRESOLVED\` verbatim. A record lacking either field is structurally invalid and must be refused by any verifier. No clause of this ratification may be read as establishing, implying or encoding historical producer identity, historical reproducibility, historical marker validity, clinical validity, A3, B or activation.

**CA-ADM-03 — issuance-seam reachability.** Add to the same document:

> Opening the historical evidence-issuance seam (\`build_empirical_evidence_record\`) is a separate, explicit, owner-granted ratification (G4). It is not implied by design review, design ratification, execution grant, execution success, or any HMAC validity. Until G4 is granted, \`historical_evidence_issuance_closed\` stands and any code path reaching it is a defect.

**CA-ADM-04 — no-second-architecture clause.** Add:

> Contemporary admission reuses, unmodified, the A1.1-R2 custody implementation and the A1.2-R2/R3/R4 verified fixtures/pipelines. Any alternative verification path, parallel loader, shadow capture, or "verified by a different route" mechanism introduced outside this design is a change requiring full re-review from A1.1 onward and is refused by default.

**CA-ADM-05 — production-gate freeze.** Reaffirm in `verify_local_bundle.py`'s review notes: the three production refusals stay unmodified until an owner grant explicitly names them; removal in any other context is out of scope for A1.x.

## 14. Owner ratification text (for the design itself — NOT a G2/G3/G4 grant)

Any owner who chooses to ratify this design signs a text of exactly this shape (to be stored with the owner's decision record; not to be committed to this repository):

> I, the owner of CardioAssist-AI, having read `docs/term1/TERM1_A1_2_R2_CONTEMPORARY_ADMISSION_DESIGN.md` at commit `<commit>` tree `<tree>`, ratify it as the design of record for a possible future contemporary admission of `cai_real_cleveland_d047_20261027T070610Z_deffa577`.
> I ratify design content only. I do **not** grant key provisioning, execution, evidence issuance, historical deserialization, A2, A3, B, any migration, any patient-visible display, any clinical claim, or any merge by this ratification.
> I acknowledge `historical provenance: UNRESOLVED`; `HISTORICAL_PRODUCER_VERSIONS=UNPROVEN`; `HISTORICAL_REPRODUCIBILITY=UNPROVEN`; `HISTORICAL_ADMISSION=CLOSED`; and that no present-day evidence can establish historical provenance.
> I retain final ratification over every later gate (G2, G3, G4), each of which requires its own separate written grant.
> Reviewers of record: Central Engineering (independent design review). Provenance discoveries are out of scope and not reopened by this ratification.

**Central Engineering sign-off for design review, when given, must likewise be explicit, dated, and name the reviewed commit/tree; silence is rejection, not approval.**

## 15. Open questions for the owner and Central Engineering (blocking design ratification)

1. Does the owner-local custody actually contain the original producer key (§4)? If not, §4.2 forces refusal at execution time — confirm before any G3.
2. Which §7 leg — (a) continuous-custody loader change (separately reviewed code) or (b) weaker explicitly-labelled attestation — will the owner accept if a future G3 is ever granted?
3. G2 provisioning: ed25519 vs HMAC for the two roles, and who witnesses provisioning?
4. Amendments CA-ADM-01…05: approved, amended, or rejected — one decision each, in writing.
5. G4 anticipated disposition: is the owner willing, in principle, to ever open the issuance seam for this artifact, or should the unsigned out-of-band report be the terminal artifact? (Affects nothing now; avoids false expectations later.)
6. Confirmation that no clause above is to be read as A2 ratification, schema ratification, or A3/B authorization of any kind.

## 16. Marker preservation statement (binding, verbatim)

`HISTORICAL_MARKER_PROVENANCE=UNRESOLVED` · `HISTORICAL_PRODUCER_VERSIONS=UNPROVEN` · `HISTORICAL_REPRODUCIBILITY=UNPROVEN` · `HISTORICAL_ADMISSION=CLOSED` · `SYNTHETIC_FIXTURE_ONLY_HISTORICAL_UNRESOLVED` · `historical provenance: UNRESOLVED`

Nothing in this design, citing it, reviewing it, or (hypothetically) ratifying it changes any of the above. Any drift in them is a defect.
