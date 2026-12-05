# D5-A finding: IBEE's `fixture_notice` is unconditional

**Status: REPORTED TO CENTRAL — NOT changed here. Requires coordination with Arena 1.**

## What was found

The pinned IBEE package (`694f42b1ab7ea02b44ecae9a29e90fba7b641c85`) emits a
`fixture_notice` field on **every** projection, doctor and patient, English and
Egyptian Arabic:

```text
term1_explanations/engine.py:858
    "fixture_notice": message("fixture_notice", language),
```

The catalog text is a constant, in both languages:

```text
en    : SYNTHETIC DEMONSTRATION ONLY: this preview uses fabricated scientific
        values and is not a patient result.
ar-EG : للعرض التوضيحي الصناعي فقط: المعاينة دي فيها قيم علمية مصطنعة ومش نتيجة لمريض.
```

The field is `required` in `term1_explanations/schema/presentation.schema.json`,
and the checked-in `fixtures/doctor_en.json` and `fixtures/patient_en.json` carry
the same string. There is no code path that suppresses it, and there is no input
field that could.

## Why it matters here

IBEE is being wired to the **actual authorized persisted result** — for the owner
that is a genuine execution of the original Cleveland D-047 model through the
authenticated application and the separate worker, producing a real scientific
row. Presenting that output with a notice that says the values are *fabricated*
would mislabel genuine evidence as invented.

The inverse matters just as much: a *fixture-sourced* preview must never lose the
notice. Central's D5-A directive names both halves of this requirement —
"Preserve the current fixture-only versus live educational-result distinction. Do
not mislabel an actual authorized educational inference as fabricated scientific
output."

## What this candidate does about it

Nothing inside IBEE. The transferred package is byte-identical to the pinned
source and no explanation text is generated or overridden by this repository.

The adapter (`backend/app/term1/explanation_adapter.py`) preserves IBEE's field
verbatim, and the API boundary labels the payload truthfully and separately via
`presentation_evidence_class`, computed from the persisted `source_kind`:

| persisted `source_kind`        | `presentation_evidence_class` | `values_are_fabricated` |
| ------------------------------ | ----------------------------- | ----------------------- |
| `synthetic_demo_patient_manual`| `AUTHORIZED_EDUCATIONAL_INFERENCE` | `false`            |
| `synthetic_demo_ocr_confirmed` | `AUTHORIZED_EDUCATIONAL_INFERENCE` | `false`            |
| *anything else*                | **refused** by the adapter    | —                       |

The A/B fixtures used by *tests* are labelled by test name and by the fixture pack
itself, never presented as a live result.

## The decision Central needs to make

One of the following, in coordination with Arena 1:

1. **Preferred:** make `fixture_notice` conditional inside IBEE on an explicit,
   non-forgeable input marker (for example the pinned package renders the notice
   only when the caller declares `evidence_class: "FIXTURE"`, defaulting to the
   notice when absent). That is an IBEE contract change and must be versioned in
   `presentation.schema.json`.
2. Retain the unconditional notice and accept that a genuine persisted result is
   labelled fabricated at the presentation layer. Rejected by this candidate as
   misleading, but it is Central's call.
3. Suppress the field at the API boundary. **Not done and not recommended** — it
   would mean this repository rewriting accepted IBEE output, which Central's
   directive explicitly forbids ("If an IBEE contract defect requires a change
   beyond the thin adapter, report the exact finding").

`PATIENT_DISPLAY_B` remains `NOT_AUTHORIZED` under every option: this finding does
not grant, imply or approach patient scientific display.
