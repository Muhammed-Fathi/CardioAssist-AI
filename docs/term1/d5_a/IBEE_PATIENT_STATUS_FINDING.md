# D5-A finding: IBEE's patient status-only projection cannot express a result-ready assessment

**Status: REPORTED — the adapter refuses rather than passing a result it cannot receive.**

## What was found

IBEE's `validate_presentation_input` (`engine.py:508–521`) validates the *pairing
of result presence and assessment status* **before** it dispatches on `role`:

```python
if result is not None and assessment["status"] not in RESULT_READY_STATUSES:
    _fail("result_status_mismatch")
if result is None and assessment["status"] in RESULT_READY_STATUSES:
    _fail("result_missing_for_ready_assessment")
```

`RESULT_READY_STATUSES = {"INFERENCE_SUCCEEDED", "PENDING_REVIEW"}`.

So for a result-ready assessment, the input **must** carry a valid scientific
result — and `_validate_result` runs its full identity, digest, governance and
score checks on it. Only afterwards does `build_patient_presentation` discard
everything scientific and return the status-only document.

## Why this is a real problem for D5-A

The status-only patient document is exactly what `PATIENT_DISPLAY_B=NOT_AUTHORIZED`
requires, but IBEE can only reach it by first **validating a scientific result**.
That forces the patient path to carry a scientific payload, which is the opposite
of the design intent: the D5-A adapter's
`render_patient_status(*, assessment, snapshot, language)` deliberately has **no
result parameter**, so no caller flag, role switch or doctor-payload reuse can
turn it into a scientific display.

Two bad options were available and **both were refused**:

* **Add a result parameter to `render_patient_status`** — re-opens exactly the
  channel D5-A must keep closed. Rejected.
* **Pass the doctor's result through and rely on IBEE to discard it** — the
  patient call would then hold a scientific result in scope and depend on a
  downstream library to drop it. This is doctor-payload reuse, which the
  directive forbids. Rejected.

## What the adapter does instead

```python
_require(
    projection["status"] not in RESULT_READY_STATUSES,
    "ibee_patient_status_requires_result_validation",
)
```

A result-ready assessment gets an **explicit refusal** from
`render_patient_status`, not a 500 and not a degraded payload. The real patient
HTTP surface is unaffected: it returns the shape-only status document from the
existing accepted C2/C3 projections, which never call this adapter for a
result-ready row.

Verified behaviour for an in-progress assessment (status `INPUT_VALIDATED`, no
current result): the status-only document renders correctly in `ar-EG` with
`presentation_status = PATIENT_DISPLAY_UNAUTHORIZED`,
`patient_display_state = STATUS_ONLY`, and no score, SHAP, LIME, digest or model
identity anywhere in the serialized document.

## Suggested contract change (for Central / Arena 1)

Split validation by role, so IBEE validates result *presence* only for the
`doctor` role:

```python
if role == "doctor":
    ...existing result/status pairing checks...
else:  # patient
    result must be absent/ignored, and status is reported, never validated against result
```

That keeps every scientific check where it belongs, and lets the patient path be
genuinely result-free. **No change is proposed here** — IBEE is a pinned package
and D5-A does not modify it.
