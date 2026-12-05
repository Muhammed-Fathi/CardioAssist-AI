# IBEE integration handoff — Arena 3 and future authorized callers

## Current state

This R1 assignment adds no route, runtime import, frontend, activation, B grant,
or OpenAPI change. The package is standalone and inert until a future caller
explicitly projects the bounded input contract. Patient display remains
`PATIENT_DISPLAY_UNAUTHORIZED / STATUS_ONLY`.

The reference package is aligned to Arena 3's pinned dashboard handoff at
`0e59cac423aecffcffd0c7fe6f4c95e1c1caf359` without modifying any Arena 3 file.
The existing shared envelope keys remain present. R1 tightens the envelope's
patient binding to an empty redacted object and adds typed evidence status; it
does not change the schema version or require a dashboard rewrite.

R1 is a presentation-compatibility checkpoint, not an execution or
authorization checkpoint. `CLINICAL_CONTENT_REVIEW=PENDING`,
`PATIENT_DISPLAY_B=NOT_AUTHORIZED`, `LIVE_INTEGRATION=NOT_PERFORMED`, and
`MERGE=HOLD` remain in force.

## Exact future call sequence

A future **doctor-side** integration must perform the existing upstream checks
first, then project only the allowlisted fields below:

1. In the persisted assessment read boundary, use the existing authorized
   scientific read `backend.app.term1.actual_integration.result_view(session,
   assessment)` after its activation/result/review/assignment checks. Do not
   read private bundle members or bypass the persisted result projection.
2. Read the immutable assessment snapshot through the existing assessment
   snapshot boundary. Project `assessment_id`, `snapshot_id`, the persisted
   `snapshot_sha256`, panel identity, source contract/kind, the five ordered
   `inputs`, exact `units`, exact `missing_reasons`, flat per-field provenance,
   and an explicit `synthetic_demo: true` marker into the IBEE `snapshot`
   object. The adapter must reject any real/non-synthetic source.
3. Project assessment status, reason code, review state, review version, and
   (when present) `current_result_id` into the IBEE `assessment` object.
4. Pass the authorized `result_view` scientific allowlist unchanged as the
   IBEE `result` object. Do not add caller authorization flags; IBEE has no
   such input. Its binding check requires the assessment and snapshot IDs to
   match and, when supplied, the current-result pointer to match.
5. In the same trusted upstream path, use the existing D3
   `verify_execution_receipt` chain. Only after that boundary has verified the
   receipt/result pair may the adapter issue
   `trusted_educational_provenance(receipt=..., snapshot=..., assessment=...,
   result=...)`. A boolean, string, arbitrary label, fabricated descriptor, or
   caller permission flag is rejected. The exact production D-047 identity
   remains fixed; no bundle substitution or bypass is available.
6. Call:

   ```python
   from term1_explanations import render_explanation

   doctor_payload = render_explanation(
       {"snapshot": snapshot, "assessment": assessment, "result": result},
       role="doctor",
       language="en",       # or "ar-EG"; no inference rerun
       provenance=trusted_provenance,
   )
   ```

7. Serialize the returned JSON to the UI transport only after the caller's
   own authorization and response-boundary checks. The output's
   `result_binding` is a display reference, not a new trust decision. If the
   typed provenance is absent, the renderer returns a doctor status with no
   scientific block rather than guessing whether the payload is genuine or
   fabricated.

A future **patient-side** integration must keep the current B gate outside
IBEE. Until B is explicitly authorized, the safe call is:

```python
patient_payload = render_explanation(
    {"snapshot": snapshot, "assessment": assessment},
    role="patient",
    language="ar-EG",
)
```

For compatibility with an existing shared envelope, a `result` member may be
present, but IBEE treats it as opaque: it is not accessed or validated. The
returned root `binding` is `{}` by design. The output contains only lifecycle
status, review status, source-mode wording, safe notices, and an evidence class;
it contains no assessment/result/snapshot identifiers, score, attribution,
model identity, raw values, or doctor scientific object. If B is later
authorized, that is a separately reviewed contract change; this package does
not grant it.

## Exact R1 schema and fixture changes

The active envelope keeps
`schema_version = cardioassist.term1.explanation_presentation/v1`; this is
intentional compatibility with Arena 3's pinned handoff and does not mean the
old unsafe projection is retained.

| Location | R1 change | Compatibility impact |
| --- | --- | --- |
| `status` | Requires `evidence_classification = {class, trusted_upstream, basis}`. Accepted emitted classes are `FABRICATED_FIXTURE`, `GENUINE_EDUCATIONAL_INFERENCE`, and `UNVERIFIED_UPSTREAM_PROVENANCE`. | Existing readers of `status.code`/`status.text` remain source-compatible; strict schema validators must adopt the R1 schema because the nested field is now required. |
| patient `binding` | Remains a required envelope key but is now `{}` (`maxProperties: 0`). | Root key remains stable; patient clients must stop expecting technical identifiers from the status projection. |
| patient scientific keys | `presentation_status` is fixed to `PATIENT_DISPLAY_UNAUTHORIZED`; feature cards, `overall_explanation`, `scientific`, and `result_binding` are empty/null. | Existing status-only patient screens remain valid; no doctor payload validation is needed. |
| doctor `binding` | Keeps assessment/snapshot/result references for doctor-side display after upstream checks. | No change to Arena 3's opaque scientific boundary. |
| `schema/patient_b_proposed.schema.json` | New separate, non-active contract with five cards, score, accessible text, signed calibrated-log-odds contribution, attribution-mass share/rank, safe provenance, LIME status, and review status. | No active consumer may load this schema; it is a Central-review artifact only. |

The active schema remains intentionally opaque for the doctor `scientific`
object, as in Arena 3. IBEE's Python validator remains authoritative for exact
identity, score/calibration/SHAP/LIME invariants. The proposed Patient B schema
is stricter and independently validates its design-only shape; it is not
accepted by `build_patient_presentation()`.

### Bilingual fixture changes

- `doctor_en.json` and `doctor_ar_eg.json` remain fabricated scientific
  references, now explicitly classified `FABRICATED_FIXTURE` and bound to the
  separate test identity.
- `patient_en.json` and `patient_ar_eg.json` remain status-only; their
  `binding` is `{}` and their JSON contains no identifier or scientific payload.
- `fixtures/proposed_patient_b/patient_b_proposed_{en,ar_eg}.json` are richer
  fabricated design/test artifacts only. They are validated against the
  separate proposed schema, are not loaded by the current renderer, and carry
  `PATIENT_DISPLAY_B_NOT_AUTHORIZED`.
- English and Egyptian Arabic fixtures preserve the same feature order, numeric
  values, signed directions, ranks, lifecycle state, review state, and LIME
  availability. Only localized copy/direction changes.

## UI state mappings and minimal downstream delta

Arena 3's pinned state vocabulary maps to the active IBEE envelope as follows:

| Upstream state | Active patient rendering | UI mapping |
| --- | --- | --- |
| `PENDING_REVIEW` | `PATIENT_DISPLAY_UNAUTHORIZED`, `STATUS_ONLY`; review text is `NOT_REVIEWED`, `ACCEPTED`, `REJECTED`, or `REASSESSMENT_REQUESTED`. | Show lifecycle/review card only; never scientific tabs or score. |
| `INFERENCE_RUNNING` | Same status-only shape with `status.inference_text`. | Loading/status copy; no partial result. |
| `INFERENCE_UNAVAILABLE` | Same shape with unavailable copy. | Unavailable banner; no substitution. |
| `INFERENCE_ERROR` | Same shape with error copy. | Error banner/retry surface owned by caller; no partial science. |
| `INFERENCE_ABSTAINED` | Same shape with abstained copy. | Abstention reason/status; no score, SHAP, or LIME. |
| `DRAFT` / `INPUT_VALIDATED` | Same shape with draft/validated copy. | Empty/pending status; no inference claim. |

Accepted, rejected, and reassessment-requested are review states, not inference
statuses; the adapter must preserve that distinction. `NOT_REVIEWED` must not
be upgraded to accepted by the UI.

The minimal downstream change is a consumer-side mapping update: retain the
existing envelope and route `role=patient` to status/review components only;
route `role=doctor` to the existing opaque scientific validator after upstream
authorization and typed provenance. No Arena 3 file, endpoint, database
migration, OpenAPI document, frontend route, or runtime import changes are part
of R1.

## React, Flutter, and Streamlit consumption

All three clients can consume the same JSON document:

- use `language` and `direction` (`rtl` for `ar-EG`) at the root;
- for `role=doctor`, render `feature_explanations` in authoritative order;
- use `submitted_value.raw` only on the doctor surface for display and preserve
  `submitted_value.display` for the localized label;
- render doctor SHAP bars from
  `scientific.shap.attributions[*].relative_magnitude`, with sign from
  `direction`; the definition is included in the payload;
- render doctor LIME only when `scientific.lime.availability == "CERTIFIED"`;
- show `status`, `review`, `notices`, and `limitations` verbatim from the
  selected language catalog;
- never create a clinical band, threshold, diagnosis, or personal risk label
  in the client;
- treat `PATIENT_DISPLAY_UNAUTHORIZED` as status-only, ignore the opaque
  doctor `result` member on patient calls, and do not infer missing fields from
  an absent array entry;
- do not display patient `binding` contents: R1 requires `{}` and no
  identifiers.

The React/Flutter/Streamlit caller should validate the JSON against
`term1_explanations/schema/presentation.schema.json` at its integration
boundary. No client should call `localhost`, a model, or an external AI
service for explanation text.

## Future integration dependency list

Required, narrowly bounded dependencies:

1. The frozen `da_a2_resting_v1` snapshot codebook and panel hash.
2. An immutable persisted snapshot with recomputed/verified binding digest.
3. An authorized, persisted scientific result projection from the existing
   result-read boundary, including the existing calibration, SHAP, LIME,
   dispersion, limitation, and identity fields.
4. The D3 execution-to-request receipt chain for any future educational
   inference execution; IBEE must never construct or substitute that receipt.
5. Upstream role/assignment/activation/review checks, including the distinction
   between `PENDING_REVIEW` and accepted review.
6. The language selected by the caller; changing it calls the pure renderer,
   not inference.
7. Clinical-content review approval before any real-world clinical use.

Not dependencies: model bytes, training background rows, signing keys,
credentials, private artifact paths, OCR engines, an NLP model, or an external
translation/AI service.

## Proposed integration delta

Arena 3 can consume the package envelope without modifying its pinned files in
this assignment: its existing patient status-only projection and doctor opaque
scientific validation remain compatible, subject to the `{}` patient binding
redaction and typed evidence status documented above. Copy the package
contract/schema and call the handoff sequence only in an isolated preparation
branch. Any eventual live import, Patient B grant, or API mapping must be a
separate Central review item because this branch explicitly performed no live
integration.

## IBEE-R2 final Patient B seam (future, separately gated)

R2 is implemented under `term1_explanations/patient_b.py` with the versioned
contract `cardioassist.term1.explanation_patient_b/v2` and schema
`schema/patient_b.schema.json`. It is intentionally not wired into the active
patient role or any route. `build_patient_presentation()` remains
`PATIENT_DISPLAY_UNAUTHORIZED` / `STATUS_ONLY`.

R2 was aligned to the actual Arena 2 D4 worker/completion path in reference
commit `da7c5ea4a889f51d42a34ad773de01944edadb34`, not to an assumed D3 receipt.
Arena 2's `EducationalExecution` carries an in-process
`ExecutionProvenance`; `complete_educational()` reasserts that live execution
and persists through the existing atomic completion path. The persisted read
uses `shap.attributions`. IBEE's R2 renderer calls the accepted R1 validator and
shared feature/ranking helpers and never runs inference or reads a model.

The only future R2 provenance input is the typed
`cai.term1.d4_execution_provenance/v1` compatibility envelope accepted by
`trusted_d4_educational_provenance()`. Arena 2 must capture it at completion,
bind it to the exact persisted result and immutable snapshot, and transport it
with the trusted read. It includes the D4 execution/request/snapshot bindings
and the exact persisted result binding. IBEE rejects absent, unverified,
D3-shaped, source-only, model-identity-only, and mismatched provenance. It
never creates a receipt at read time. The existing R1 D3 helper remains only for
the accepted doctor compatibility path.

Arena 2 also owns the typed `PatientBAuthorization` capability. Its
void-returning exact-binding assertion is the only authorization seam accepted
by R2; IBEE supplies no grant factory, route, role switch, boolean gate, or
fabricated authorized label. The future call is:

```python
patient_b = build_patient_b_presentation(
    {"snapshot": snapshot, "assessment": assessment, "result": result},
    authorization=arena2_trusted_patient_b_capability,
    language="en",  # or "ar-EG"
    provenance=arena2_d4_provenance_descriptor,
)
```

Arena 3 owns the UI. The reference commit inspected for this seam is
`021ae91393e02b02b76ab12229a0672ed773b3eb`; no Arena 3 file was changed. Arena
3 may consume the R2 schema only after Arena 2 has performed its trusted call.
It must preserve bilingual numeric/direction parity, show the explicit zero to
one scale, all five cards, source/manual/OCR semantics, review state, and
certified-or-withheld LIME state without adding clinical labels. Live API/UI
integration remains unperformed and requires Central review.
