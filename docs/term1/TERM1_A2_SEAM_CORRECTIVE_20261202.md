# Term-1 A2 — SEAM CORRECTIVE IMPLEMENTATION (D-SEAM-1)

**Status: CANDIDATE for Central Engineering review. NOT accepted, NOT operational.**
`A2 execution status: NOT_RUN` · `A3 and B status: NOT_AUTHORIZED` ·
`HISTORICAL_ADMISSION=CLOSED` · provenance/marker provenance `UNRESOLVED` ·
historical producer versions `UNPROVEN`.

Branch `arena/b7a7d9ec-cardioassist-ai`, parent commit
`da19ba413416458e8f1b4108d81bb64450ff8054` (tree
`fe10d031e617c90001a28fd546deffaa8bedc5d0`). This session implements the
corrective action requested after review of that commit. **DEV-01 remains a
recorded deviation.**

Supersedes the execution path of `admission_candidate.py` (which is left byte-untouched
and still contains the F01 double-execution defect — see §7).

---

## 1. The defect that produced the whole design

The accepted conditional pipeline (`conditional_historical.evaluate_conditional`)
performs its synthetic load inside step 8, together with the scientific battery.
"Calling it to verify" therefore *deserializes*; calling it alongside a worker
deserializes **twice** and leaves one load pathname-dependent. That is F01, and it
is structural, not a bug in a line of code.

The prior candidate tried to satisfy it by keeping two routes
(`FABRICATED_INVENTORY_BINDING_ONLY` vs `FABRICATED_DEVELOPMENT`), which is exactly
the "two disconnected loaders" the review forbade.

**This implementation removes the need for two routes.** A probe proved the
marker-bearing accepted-inventory twin loads through
`ResearchCadPredictor._construct_from_sources` when given a
`VerifiedBundleDescriptor` with `producer_authenticated=True`,
`safe_for_pickle_deserialization=True`,
`integrity_verified_only_not_authenticated=False` and the six sibling digests —
score `0.618095484324217`, `RESEARCH_ONLY`. The same bytes that carry the
authenticated source digest therefore also carry the executed science. One lane.

## 2. The chain as built (`term1_ai_worker/a2_seam.py`, 857 lines)

```
capture exact bytes (optional native handle pinning)
  -> build_trusted_snapshot      authenticate with the ACCEPTED verifier, then freeze
  -> verify_authorization        signed, trusted-key, in-window, above high-water
  -> measure_runtime             measured, never declared
  -> execute_in_snapshot         ONE byte-only deserialization + accepted science
  -> verify_worker_continuity    identity/manifest/source/panel/six siblings
  -> SeamRecord + verify_record_digest
```

No caller argument selects the lane, supplies a digest, or declares authentication.
`build_trusted_snapshot` has no `lane`, no `expected_source_sha256`, no
`expected_marker_sha256`, no `producer_authenticated` parameter (asserted by test).

### F01 — one execution, no pathname dependence
* `evaluate_conditional` is never imported or called: asserted by an AST walk over
  every `Import`/`ImportFrom`/`Attribute`, and by a spy that must record zero calls
  during a full run.
* The descriptor handed to the accepted constructor points at
  `<trusted_root>/__unbound__<bundle>` — **a path that does not exist**. The load
  succeeds anyway, which is the proof it is byte-only; the run measures and reports
  `unbound_descriptor_path_absent: True`. A pathname-dependent loader could not have
  succeeded.
* A run under a patched `builtins.open` that raises on any call still completes with
  exactly one deserialization.
* The single deserialization is guarded: a second construction on the same trace
  raises `duplicate_deserialization`.

### F02 — genuinely immutable snapshots
* `TrustedSnapshot` is a `frozen` slotted dataclass; mappings are
  `MappingProxyType` over private copies; bytes are `bytes`.
* `_freeze` is the only construction path, gated by a single-use `_BuildOnce`
  capability (`snapshot_capability_already_built` on reuse).
* A `seal` covers lane, custody, identity, the six digests and every file digest, so
  mutating *identity* (which the digests cannot see) is detected:
  `snapshot_not_immutable` — test-pinned.
* Caller-mapping aliasing cannot change the snapshot (tested), and a caller digest
  map cannot authorize a load (tested).
* **Custody is not transferable**: `__reduce__`/`__getstate__` raise
  `snapshot_not_transferable`. A worker rebuilds its own snapshot from the captured
  bytes through the same boundary — custody never crosses a process boundary.

### F03 — the loader authenticates
* Authentication is delegated to the **already-accepted** verifiers, not
  re-implemented (CA-ADM-03/04/05): `captured_bundle.verify_captured_bytes` for the
  accepted inventory, `harness.authenticate_synthetic_development_capture` for the
  development inventory. Both run with the producer key **inside** the boundary.
* Six-sibling binding is enforced twice: by the accepted verifier, and again by
  `_bind`, which recomputes each digest/size from the bytes instead of trusting the
  manifest table. Mutating the manifest table alone is refused (test-pinned).
* The development inventory (no `research_authorization`) is refused with
  `snapshot_inventory_lacks_authenticated_source`: no authenticated source digest
  exists, and a caller-declared one is never accepted to fill the gap.
* A forged `research_authorization` block added by a caller breaks the producer HMAC
  and is refused.
* The marker is unsigned, so its digest is authorized by the **signed grant**
  (`identity` includes `marker_sha256`), not by a caller argument.

### F04 — the actual loader in an actual worker
`tests/.../test_term1_a2_seam_single_path.py::test_the_actual_loader_executes_a_science_in_a_separate_process`
spawns a real `multiprocessing` child (`spawn`, not `fork`). Only captured bytes,
paths and the signing key cross the boundary. The child rebuilds the snapshot through
the same trust boundary, runs the same loader, measures its own runtime, and returns
execution-derived evidence. Continuity is verified by `verify_worker_continuity` (a
production helper, not a test assertion): identity, manifest digest and all six
siblings match the parent's authenticated snapshot; child exit code is 0. The child
also refuses a historical snapshot (`historical_loading_not_ratified`).

### F05 — evidence by measurement
Measured per run: deserialization count, loader invocation count, absent-descriptor-
path check, `measure_runtime()` (actual interpreter and library versions), the
accepted scientific battery on the executed model (32-coalition additivity, max
discrepancy, calibration check, SHAP sum check, LIME status, repeatability, fixture
counts), cleanup (zero files written, no database, no lingering process, buffers
released) and the control booleans. No fixed success metadata, no caller custody
labels.
`verify_record_digest(record)` lets a third party recompute the digest over
state / effect / custody / lane / governance / execution, so relabelling is
detectable, not merely forbidden: calling a synthetic run `historical_artifact`,
claiming `NATIVE` custody, claiming `ACCEPTED`, or editing a sibling digest all
raise `evidence_record_tampered` (each tested).

### F06 — implementation package, no issuance
`docs/term1/TERM1_A2_EMPIRICAL_IMPLEMENTATION_PACKAGE_20261202.md` (276 lines):
scope of the requested authorization, the four required signed artefacts, roles,
commit/tree/deployment binding, four-way key separation, expiry/revocation/rollback
protection, native custody evidence, sanitized evidence + independent verification,
the exact ten-step run sequence, and **D1–D9** as the decisions only the owner and
Central can make. It reuses the accepted `term1.a2.empirical-authorization/v1` and
`term1.a2.empirical-evidence/v1` formats. **No key created, no grant issued, no
historical evidence reconstructed, no artifact executed.**

---

## 3. Negative controls (all exercised, all refusing)

| Control | Refusal code |
|---|---|
| Mutation after capture | `snapshot_capture_unauthenticated` / `snapshot_not_immutable` |
| Incomplete inventory | `snapshot_inventory_incomplete` |
| Substituted sibling | `snapshot_capture_unauthenticated` |
| Manifest files-table tamper | `snapshot_inventory_incomplete` |
| Source/panel/identity incomplete | `snapshot_identity_incomplete` |
| Manifest unauthenticated (wrong key) | `snapshot_capture_unauthenticated` |
| Inventory without authenticated source | `snapshot_inventory_lacks_authenticated_source` |
| Unauthorized deserialization | `authorization_absent` |
| Duplicate deserialization | `duplicate_deserialization` |
| Pathname fallback | `pathname_fallback_prohibited` (also structurally impossible) |
| Unauthorized real-shaped artifact | `historical_loading_not_ratified` |
| Fabricated evidence relabelling | `evidence_record_tampered` |
| Worker identity mismatch | `worker_identity_mismatch` |
| Warning-strict runtime | `-W error` run of the whole lane; execution inside `warnings_strict_scope` |
| Cleanup/control failure | `execution_control_failed` |
| Absent / invalid / untrusted / expired / stale / wrong-route grant | six distinct codes |

## 4. Independent mutation audit (the strongest evidence here)

Twenty deliberate defects were injected into `a2_seam.py`, one at a time, and the
lane was re-run to confirm it **notices**. Everything was restored and byte-compared.

First pass caught 14/20. The six **uncaught** defects exposed genuinely untested
guards, and tests were added for each:

| Uncaught defect | Test added |
|---|---|
| signature not verified at all | `test_tampered_grant_payload_is_refused`, `test_grant_signed_by_another_key_with_a_borrowed_key_id_is_refused` |
| payload not domain-separated | `test_a_signature_over_the_unprefixed_payload_is_refused` |
| second-layer sibling binding skipped | `test_second_layer_sibling_binding_is_independently_enforced` |
| snapshot seal not verified | `test_seal_catches_post_freeze_identity_mutation` |
| grant lane not compared | `test_grant_lane_must_match_the_captured_lane` |
| absent-descriptor-path probe not measured | `test_the_descriptor_path_is_proved_absent_at_run_time` |

After the additions, all injected defects are caught. (One honest note: the
"signature not checked" mutation is only visible because a *correct* key id is used;
the earlier untrusted-key test passes on the key-id comparison alone, which is why it
did not catch it.)

## 5. Measured results

Environment: Linux, Python **3.11.2** (pins are 3.12.9), numpy 1.26.4, scipy 1.15.3,
scikit-learn 1.6.1, joblib 1.4.2, threadpoolctl 3.6.0.

| Suite | Command | Result |
|---|---|---|
| New lane | `pytest tests/experiments/test_term1_a2_seam_single_path.py -q -W error` | **60 passed** |
| Affected boundaries | new lane + `test_term1_a2_admission_candidate.py` + `test_term1_protected_loading_seam.py` + `test_term1_conditional_historical.py` + `test_term1_verified_byte_loader.py` + `test_term1_captured_bundle.py` + `test_term1_manifest_evidence.py`, `-W error` | **230 passed, 1 failed, 1 error** (both pre-existing; see §6) |
| Operational admission | `pytest tests/backend/test_model_artifact_admission.py -q` | **177 passed** |
| Whole `tests/experiments` | `-q` | **1699 passed, 1 failed, 35 errors**, 20 skipped |
| Whole `tests/experiments` | `-q -W error` | **1704 passed, 41 failed, 2 errors**, 20 skipped |
| Baseline, same six failing files, no candidate files | `-W error` | **148 passed, 41 failed, 2 errors** — identical |

`test_term1_a2_seam_single_path.py` contains **0** references in the 41 failures.

## 6. Evidence-record correction (explicit)

The previous session's evidence record was wrong to imply a clean regression
comparison and is corrected in place
(`TERM1_A2_PROTECTED_ADMISSION_CANDIDATE_20261202.md` §4.0):

* The full suite **with** the prior candidate failed **43 / 37 errors**. That is not
  a clean run and is not described as one.
* 35 of the errors are `importlib.metadata.PackageNotFoundError: No package metadata
  was found for openpyxl` (`test_research_evidence.py` 25, `test_rh04_report_assembly.py`
  10). Installing `openpyxl` makes those two files **47 passed** — cause identified,
  removable, unrelated to this work.
* The remaining `-W error` failures reproduce **identically at baseline** on the same
  files (41 failed / 2 errors both sides), so no pass/fail transition is attributable
  to this work. The two in the focused table are
  `test_term1_protected_loading_seam.py::test_runtime_gate_is_measured_not_asserted`
  (host Python is 3.11.2, not the 3.12.9 pin) and `::test_full_chain_positive_path`
  (error at baseline too).

## 7. What is deliberately NOT done

* `admission_candidate.py` is **unchanged**. It still contains the F01 defect. The
  new module supersedes its execution path; deleting or rewiring the old module is a
  review decision, so both exist for comparison. **The F01 defect is fixed in the new
  path, not in the old file.**
* The historical lane is a **closed switch**. It refuses before authorization, before
  runtime, before any byte is interpreted, in the parent and in the child. Enabling
  it is not implemented — that is the point of §2.1/§6 of the package doc.
* No native Windows custody was produced (not possible here). No evidence was issued.
* The accepted pipeline's step-8 synthetic-eligibility refusal was **not** bypassed;
  the seam keeps the decision procedure and does the load itself. Reconciling those
  two policies for the empirical route is **D9**, an owner/Central decision.

## 8. Remaining native Windows requirements (unchanged, still required)

* **W-1** the new lane on Python **3.12.9** with `-W error` (exit code, summary, exact
  HEAD/tree, interpreter), expecting `runtime_qualification=PINS_MATCH` and
  `evidence_qualification=FULL`.
* **W-2** the same unpatched, so the positive path is native.
* **W-3** `WindowsBundleCapture` two-account NTFS custody with reparse/ACL/hardlink
  refusals, and `custody=NATIVE_HANDLE_PINNED` in the record.
* **W-4** a Job-Object/two-account worker leg on this connected byte-only loader.
* The sandbox run reports `SIMULATED_CAPTURE_BYTES`; a mocked runtime is never native
  evidence.

## 9. Decision requested

Central Engineering: review, then either accept the mechanism (and authorise removal
of the superseded `admission_candidate.py` execution path) or reject it. The owner:
decide **D1–D9** in the implementation package. Until then the empirical route
remains unimplemented and no A2 evidence may be issued.
