# Term-1 A2 — empirical verification completion candidate (R01–R06)

**Status: CANDIDATE for Central Engineering review. NOT operational.**
`HISTORICAL_ADMISSION=CLOSED` · `HISTORICAL_PROVENANCE=UNRESOLVED` ·
`MARKER_PROVENANCE=UNRESOLVED` · `HISTORICAL_PRODUCER_VERSIONS=UNPROVEN` ·
`LEGACY_EVIDENCE_ISSUANCE=CLOSED` · `A2=NOT_RUN` · `A3=B=NOT_AUTHORIZED`.

Parent `028d6e9376777528d437d6a3b0d5236ccc65f019` (tree
`a118375da51d7c235e30182ae03b28fbe48ba77c`). Owner direction recorded:
`D-A2-1 = NOT_SELECTED_ON_AVAILABLE_EVIDENCE`,
`D-A2-2 = OWNER_APPROVED_ENGINEERING_DIRECTION`, `EMPIRICAL_ROUTE = SELECTED`.
No execution grant was issued, no key was provisioned, and the owner's artifact was
not read, deserialized or relabelled.

---

## 1. The connected path, as implemented

```
capture (native-capable, independently pinned identity)     a2_seam.capture_and_authenticate
  -> immutable authenticated bytes                           a2_seam.TrustedSnapshot
  -> verified scoped authorization                           a2_seam_worker.verify_authorization
  -> isolated worker process                                 a2_seam_connected._spawn_worker
  -> runtime measured INSIDE the worker                      a2_seam_worker.measure_runtime
  -> one byte-only deserialization                           a2_seam_worker._construct
  -> complete scientific + refusal verification              a2_seam_worker.scientific_controls
  -> measured cleanup                                        a2_seam_connected.measure_cleanup
  -> verified sanitized evidence envelope                    a2_seam_evidence.issue_envelope
```

Four new modules: `a2_seam_worker.py` (the only code that deserializes),
`a2_seam_trust.py` (the local trust boundary), `a2_seam_evidence.py` (issuance and
verification), `a2_seam_connected.py` (the one executable entry). The previous
`a2_seam.py` is retained and corrected where R03/R04 required it.

## 2. R01–R06 dispositions

| # | Disposition |
|---|---|
| **R01** Worker authorization continuity | **Fixed.** The worker receives the signed grant and the *public* anchor, re-derives the artifact identity and six sibling digests from the bytes, verifies the grant itself against the configured anchor, window, high-water, commit/tree/deployment, owner≠reviewer and identity, and mints its own single-use `VerifiedExecution` token bound to the bytes' seal. There is no callable snapshot+lance loading path: `run_worker(brief)` requires a grant, and `run_connected` takes no snapshot. Asserted by AST that the worker defines no `execute_in_snapshot`/`run_seam`, and by tests that a grant-free brief refuses. |
| **R02** Runtime trust | **Fixed.** `run_connected` and `WorkerBrief` have no runtime parameter at all (asserted via `inspect.signature`). The worker measures its own runtime before deserialization and *derives* `technical_only` from that measurement. A caller cannot declare either. |
| **R03** Broken native entry | **Fixed.** `capture_and_authenticate` now takes a `PinnedArtifactIdentity`, validates both digests as 64-hex, and passes the independently pinned manifest and source digests into the accepted `WindowsBundleCapture.capture_and_verify`. The empty-string source path is gone; it refuses `pinned_identity_mismatch`. The identity is *not* derived from the artifact under admission. |
| **R04** Custody and cleanup evidence | **Partly fixed, and labelled honestly.** Custody is returned by the capture boundary that actually ran (native route = `NATIVE_HANDLE_PINNED`), never declared by a caller; the connected path has no `custody` parameter. Cleanup is *measured* (worker exit code, leftover scratch entries, files written, processes, database) and a real leftover is detectable. The record digest remains **unkeyed bookkeeping** and is documented as such — authenticity comes only from the signed envelope. |
| **R05** Worker implementation | **Fixed.** The worker entry moved out of the test module into `a2_seam_worker.py`. The parent's claims are not trusted: the child re-derives identity and all six digests itself and the parent then compares. The producer HMAC key, evidence key and review anchor never cross the boundary — only the Ed25519 public key and a scratch path (asserted). The accepted Windows account isolation / protected staging / Job-Object components are specified as the production containment in the Windows procedure; wiring the connected worker into `execute_protected_stage_session` is the remaining W-4 step. |
| **R06** Scientific and record completeness | **Fixed.** `scientific=False` refuses in the parent *before* any capture and again inside the worker before any load. Issuance requires 16 named controls including the complete four-fixture inventory (2 verified, 2 abstained, 0 other), exact 2^5 coalitions, repeatability, calibration, SHAP sum, LIME policy, research-only eligibility and discrepancy ≤ 1e-9 — never additivity alone. `admission_candidate.py` stays superseded and unreferenced (asserted). |

## 3. Authorization and evidence implementation delivered

* **Four separated roles** (`a2_seam_trust`): producer HMAC, execution authorization
  (Ed25519), evidence issuance (HMAC), review anchor. Shared key material between any
  two roles is refused at construction (`trust_anchors_not_separated`).
* **Strict canonical parsing + signature verification** reusing the accepted
  `empirical_authorization` parsers for the evidence record and envelope; the
  connected path reuses the accepted `strict_json` and `captured_bundle` boundaries.
* **Exact binding**: commit, tree, deployment, ten identity keys, six sibling digests,
  and the marker digest (D7) inside the signed grant.
* **Owner/reviewer identity**: distinct, both non-empty, owner not in an excluded set.
* **Expiry and revocation**: signed offline window (`not_before` ≤ now < `expires`);
  a local revocation list checked before execution and before issuance; offline
  revocation is declared unknown until materialized.
* **Atomic single-use + high-water** (`ConsumptionState`): exclusive-create + fsync +
  atomic rename; a consumed id is refused on replay and a regressed sequence is
  refused. The declared limitation is explicit (`NOT_PROOF_AGAINST_FULL_SYSTEM_RESTORE`).
* **Evidence classification**: every envelope is stamped `FABRICATED_TEST` or
  `OWNER_LOCAL_GENUINE` from the *boundary* (native host, non-test anchors, native
  custody) — never from a caller argument. Verification of a fabricated envelope
  structurally succeeds and then refuses as genuine.
* **Key-count terminology reconciled**: four *trust roles* of which three are
  signing/authentication keys; the Windows ACL identity is **not** a signing key, and
  the review record requires its own explicitly configured review anchor. This
  candidate invents no real external authority and does not imply Central Engineering
  holds a signing identity — every authority used in tests is generated in-test and
  labelled test-only.

## 4. Proposed D1–D9 as built

| D | Policy | Status in code |
|---|---|---|
| D1 | bounded offline validity interval | implemented (`not_before`/`expires`), no online service |
| D2 | protected local monotonic consumption state | implemented with atomic write; rollback assumption declared, **not** overclaimed |
| D3 | separated authorization/evidence/review roles | implemented and enforced |
| D4 | atomic local revocation + offline limitation | implemented and documented |
| D5 | grant binds the authenticated capture | implemented (identity + six digests + marker) |
| D6 | reference comparisons or `NOT_AVAILABLE` | `IssuanceContext.reference_status`; no fabrication |
| D7 | signed marker digest binding | implemented inside the grant identity |
| D8 | native evidence only from the owner host | enforced by classification and by the off-pin refusal |
| D9 | separate contemporary empirical lane; historical stays closed | `contemporary_empirical` route exists; historical refuses unconditionally in the worker before any byte is read |

## 5. Focused results (measured)

Environment: Linux, Python 3.11.2 (pins are 3.12.9), full research pins otherwise.

| Suite | Result |
|---|---|
| `test_term1_a2_seam_connected.py -W error` | **42 passed, 5 skipped** (skips are issuance tests that cannot run off-pin) |
| Connected + single-path lanes together, `-W error` | **102 passed, 5 skipped** |
| All A2-seam boundaries, `-W error` | **272 passed, 5 skipped, 1 failed, 1 error** — both pre-existing off-pin items in `test_term1_protected_loading_seam.py` |
| `tests/backend/test_model_artifact_admission.py` | **177 passed** |

**Mutation audit of the new guards** (12 injected defects, restored and byte-compared
after each):

| Injected defect | Result |
|---|---|
| worker skips authorization | CAUGHT (15 failures) |
| worker trusts the parent's identity | CAUGHT (11) |
| runtime not measured | CAUGHT (3) |
| roles not separated | CAUGHT (1) |
| consumption not single-use | CAUGHT (2) |
| high-water not advanced | CAUGHT (3) |
| signature + key-id verification removed | CAUGHT (2) |
| cleanup not measured | CAUGHT (1) |
| technical-only made issuable | CAUGHT (1) |

Two injected defects were **not** caught, and both were investigated rather than
waved through:

* *"science gate removed"* and *"controls aggregation removed"*. Verified in a fresh
  interpreter against an accepted fixture: the run still refuses, because
  `scientific=False` trips the complete-inventory control before the explicit gate is
  reached. This is genuine defence-in-depth, not a test gap. The explicit refusal
  remains as the primary guard (it is also what protects the parent-side
  `scientific=False` test, which has no witness).
* A third, *"revocation ignored"*, could not be applied because the anchor name in the
  mutation did not exist; revocation is covered by `test_revoked_grant_is_refused`.

## 6. Limitations, stated plainly

* **No native custody was produced here.** The connected snapshots report
  `SIMULATED_CAPTURE_BYTES`; `NATIVE_HANDLE_PINNED` can only come from W-3.
* **No evidence was issued in this session.** On this host the runtime is off-pin, so
  the worker marks the run technical-only and issuance refuses by design. The five
  skipped tests exercise exactly that path and will run on W-1.
* **Containment.** The worker is a real spawned child, but it is not yet running inside
  the accepted protected staging + Job-Object host. That wiring is W-4 and is not
  claimed as done.
* **The record digest is bookkeeping.** It is unkeyed and recomputable; it detects
  accidental or naive relabelling, not an adversary. Only the signed envelope is
  authenticated.
* **Rollback protection is bounded** to the state file and says so.
* **The historical bundle was never read**, so the `contemporary_empirical` route is
  implemented but untested against real bytes — by design.

## 7. Decisions still requiring owner/Central ratification

1. Ratify D1–D9 **as implemented**, in particular the offline validity interval and
   the named custodian for the consumption state (D1/D2).
2. Approve the four-role separation and name the **review trust anchor** (D3).
3. Approve the revocation source and the acknowledged offline blind spot (D4).
4. Confirm the marker-digest-in-grant binding is the accepted custody-free binding (D7).
5. Accept that native evidence must originate on the owner's Windows host (D8).
6. Decide whether the accepted evaluator's step-8 synthetic-eligibility rule is relaxed
   for the empirical route or whether this seam's independent decision procedure is
   ratified in its place.
7. Ratify wiring the connected worker into the accepted Job-Object containment (W-4).

## 8. Smallest genuine owner-local prerequisites for actual A2 execution

1. Exact-tree review of this commit and acceptance of the four new modules.
2. A genuine execution-authorization authority (Ed25519) configured off the artifact,
   plus its public anchor — not a test key.
3. A genuine review record signed by a reviewer distinct from the owner.
4. Explicit owner authorization to read the original bundle on that host, with the
   exact artifact/source/marker/panel pins and the six sibling digests.
5. A named custodian and backup policy for the consumption state.
6. A Windows host with Python 3.12.9 and the research pins, and a completed W-3
   custody run.

Until 1–6 exist, the historical lane stays closed and no A2 evidence can be issued.
