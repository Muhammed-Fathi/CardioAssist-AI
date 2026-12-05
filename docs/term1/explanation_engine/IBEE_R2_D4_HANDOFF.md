# IBEE-R2 future Patient B handoff

**Checkpoint:** `IBEE_R2_FINAL_PATIENT_RENDERER`
**Contract:** `cardioassist.term1.explanation_patient_b/v2`
**Status:** implementation-ready future contract; `PATIENT_DISPLAY_B=NOT_AUTHORIZED`
**Clinical use:** `NOT_AUTHORIZED`
**Clinical-content review:** `PENDING`

## Scope and safety boundary

R2 adds a standalone, pure patient-scientific transformation under
`term1_explanations/patient_b.py`. It does not change the ordinary patient
renderer, route, API, role projection, inference worker, database, or client.
The existing `build_patient_presentation()` path remains
`PATIENT_DISPLAY_UNAUTHORIZED` with `patient_display_state=STATUS_ONLY`, even
when a result-shaped object is supplied.

`build_patient_b_presentation()` is a separate function. It has no `role`
selector and accepts no authorization boolean, label, environment flag, or
caller-provided activation status. It requires:

1. the exact R1 production presentation input, validated by the shared R1
   snapshot/assessment/result validator;
2. an `EvidenceDescriptor` issued by
   `trusted_d4_educational_provenance()` from the trusted Arena 2 D4 completion
   seam; and
3. an Arena 2-supplied object implementing the typed, void-returning
   `PatientBAuthorization.assert_patient_b_scope(assessment_id, snapshot_id,
   result_id)` assertion.

Arena 2 owns issuance, expiry, assignment, consent, operational authorization,
and the exact-bound assertion. IBEE has no capability constructor, grant
factory, route, patient-role switch, or authorization minting path. A returned
boolean or label is rejected. A successful assertion returns `None`; refusal
raises and is projected as `patient_display_b_not_authorized`.

The R2 response is educational research output only. It contains the
calibrated research score on an explicit zero-to-one scale, patient-safe
limitations, five bilingual feature cards, source/manual/OCR semantics, actual
review state, certified-or-withheld LIME state, and model-relative signed
*direction* plus relative absolute-attribution share/rank. It does not contain
raw scores, log-odds, result/snapshot/assessment identifiers, artifact
metadata, model identity, thresholds, clinical bands, personal-risk
percentages, diagnosis, treatment, or causal claims. Signed direction is
reported as `positive`, `negative`, or `neutral`; no signed numeric attribution
is placed on the patient surface.

## Actual Arena 2 D4 seam inspected

The seam was read from Arena 2 reference commit
`da7c5ea4a889f51d42a34ad773de01944edadb34` before R2 implementation:

- `term1_ai_worker/d4r1_educational_executor.py` executes from the persisted
  `DispatchBinding`, requires a revision-bound activation, and returns an
  `EducationalExecution` containing the live result, scientific projection,
  envelope, `ExecutionProvenance`, authenticated artifact identity/governance,
  and sibling hashes.
- `term1_ai_worker/d4r1_execution_provenance.py` records the request digest,
  execution identity, exact assessment/attempt/snapshot/generation bindings,
  fence hash, worker/admission pins, reviewed execution commit/tree, artifact
  manifest, process, and monotonic projection instant in its in-process ledger.
- `term1_ai_worker/d4r1_educational_completion.py` reasserts the live execution
  and projection, checks the dispatched request and authenticated governance,
  constructs the stored mapping, then calls the existing atomic completion
  path. It does not hand IBEE a standalone D3 receipt.
- `backend/app/term1/actual_integration.py::result_view` is the persisted
  scientific read. Its result payload has `shap.attributions` (the accepted
  actual shape), not a `shap.contributions` list. R2 calls the R1 validator and
  shared card/ranking machinery; it never independently recomputes inference.

### Compatibility descriptor

`term1_explanations.provenance.trusted_d4_educational_provenance()` accepts
only the exact-key `cai.term1.d4_execution_provenance/v1` compatibility
mapping. Its first fields mirror Arena 2's `ExecutionProvenance.as_dict()`;
its completion-bound fields carry the exact persisted `result_id` and
`result_sha256`. The function verifies:

- D4 schema, educational scope, request-digest equality, and typed hash/UUID/
  generation/process/time shapes;
- execution-to-assessment, snapshot, snapshot digest, result, result digest,
  and current-result-pointer equality;
- the frozen panel/source contract and synthetic educational scope; and
- the persisted research-only result governance and accepted scientific
  identity.

This helper **does not create a receipt**. Arena 2 must capture and retain the
D4 descriptor at the completion boundary and transport it with the exact
trusted result binding. IBEE must reject an absent, D3-shaped, relabeled,
source-only, model-identity-only, or mismatched descriptor. In particular, no
read-time `result_view` call may reconstruct a receipt or manufacture genuine
provenance from the persisted result's source/model fields.

The old `trusted_educational_provenance()` D3 helper remains only for the
accepted R1 doctor compatibility contract. It is deliberately not accepted by
R2 Patient B.

## Patient B call shape for a future Arena 2 integration

The call is intentionally separate from the ordinary patient role projection:

```python
from term1_explanations import build_patient_b_presentation

patient_b = build_patient_b_presentation(
    {"snapshot": snapshot, "assessment": assessment, "result": result},
    authorization=arena2_trusted_patient_b_capability,
    language="ar-EG",  # or "en"; language never reruns inference
    provenance=arena2_d4_provenance_descriptor,
)
```

The adapter must project the same immutable snapshot, assessment state, and
persisted result that passed the upstream trusted read. It must not pass a
caller role, `authorized=True`, fabricated evidence class, D3 receipt, raw
worker envelope, artifact identity as proof, or a new inference result. The
returned contract is validated by
`term1_explanations/schema/patient_b.schema.json` before transport.

## Arena 3 seam

Arena 3 owns the actual client UI. The reference dashboard commit inspected
for this handoff is `021ae91393e02b02b76ab12229a0672ed773b3eb`; no Arena 3 file
was modified. The client should consume the versioned R2 JSON only after
Arena 2 has made its trusted call. It must:

- preserve English/Egyptian-Arabic numeric, direction, feature-order, and
  review-state parity;
- render `research_score.scale` explicitly as zero to one and show the
  accessible limitations verbatim;
- show source mode and the OCR-not-clinician-verified fact;
- render all five complete cards, including submitted values/units or verified
  source categories, general medical relevance, cardiovascular/body relevance,
  model-relative direction, share, and rank;
- show LIME as certified or withheld without inventing fallback weights; and
- never add a clinical band, diagnosis, recommendation, probability, threshold,
  or patient identifier in the UI.

The ordinary patient screens and routes remain status-only. The current Arena 3
reference client was not live-integrated in this checkpoint; any route,
transport, capability inventory, or UI activation is a separate Central review
item.

## Review disposition

- `CLINICAL_CONTENT_REVIEW=PENDING`
- `PATIENT_DISPLAY_B=NOT_AUTHORIZED`
- `CLINICAL_USE=NOT_AUTHORIZED`
- `LIVE_INTEGRATION=NOT_PERFORMED`
- `MERGE=HOLD`
