# IBEE integration handoff — Arena 3 and future authorized callers

## Current state

This assignment adds no route, runtime import, frontend, activation, B grant, or
OpenAPI change. The package is standalone and inert until a future caller
explicitly projects the bounded input contract. Patient display remains
`PATIENT_DISPLAY_UNAUTHORIZED / STATUS_ONLY`.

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
   such input. Its available binding check requires the assessment and snapshot
   IDs to match and, when supplied, the current-result pointer to match.
5. Call:

   ```python
   from term1_explanations import render_explanation

   doctor_payload = render_explanation(
       {"snapshot": snapshot, "assessment": assessment, "result": result},
       role="doctor",
       language="en",       # or "ar-EG"; no inference rerun
   )
   ```

6. Serialize the returned JSON to the UI transport only after the caller's
   own authorization and response-boundary checks. The output's
   `result_binding` is a display reference, not a new trust decision.

A future **patient-side** integration must keep the current B gate outside
IBEE. Until B is explicitly authorized, the safe call is:

```python
patient_payload = render_explanation(
    {"snapshot": snapshot, "assessment": assessment, "result": result},
    role="patient",
    language="ar-EG",
)
```

This always returns the allowlisted status-only patient shape and never exposes
scientific fields. If B is later authorized, that is a separately reviewed
contract change; this package does not grant it.

## React, Flutter, and Streamlit consumption

All three clients can consume the same JSON document:

- use `language` and `direction` (`rtl` for `ar-EG`) at the root;
- render `feature_explanations` in authoritative order;
- use `submitted_value.raw` only for display and preserve `submitted_value.display`
  for the localized label;
- render SHAP bars from `scientific.shap.attributions[*].relative_magnitude`,
  with sign from `direction`; the definition is included in the payload;
- render LIME only when `scientific.lime.availability == "CERTIFIED"`;
- show `status`, `review`, `notices`, and `limitations` verbatim from the
  selected language catalog;
- never create a clinical band, threshold, diagnosis, or personal risk label
  in the client;
- treat `PATIENT_DISPLAY_UNAUTHORIZED` as status-only and do not infer missing
  fields from an absent array entry.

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

Arena 3 can consume the package without modifying the existing backend or UI
in this assignment: copy the package contract/schema and call the handoff
sequence above in an isolated preparation branch. Any eventual live import
must be a separate review item because this branch explicitly performed no live
integration.
