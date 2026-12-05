# D5-A finding: IBEE pins the REAL D-047 identity, so the fabricated fixture cannot render

**Status: REPORTED — the adapter is correct; the Arena test artifact is the limit.**

## What was found

The pinned IBEE package validates the scientific identity in its `result` object
against five constants (`term1_explanations/constants.py`):

```text
model_id        = cai_real_da-a2_da_a2_resting_v1
model_version   = 0.2.0
protocol_id     = CAI-D047-CLEVELAND-EXPLORATORY-V1
execution_profile = CLEVELAND_D047_FROZEN_V1
bundle_dir_name = cai_real_cleveland_d047_20261027T070610Z_deffa577
```

Any mismatch raises `ExplanationRefusal("result_identity_mismatch")`
(`engine.py:486–488`).

**That five-tuple is exactly the owner's real model identity** — it matches the
identity in Central's accepted D4-R4 evidence. The package is therefore correct,
and it is correct in a way that matters: it refuses to explain a result that
claims to come from a different bundle.

## Why Arena cannot exercise the full render

Arena is forbidden from executing the owner's original model, so its evidence
uses the established authenticated **fabricated real-shaped** artifact
(`tests/experiments/d4r1_fabricated_real_artifact.py`). That artifact reproduces
four of the five identity fields exactly:

| field | fabricated fixture | IBEE pin | match |
| --- | --- | --- | --- |
| `model_id` | `cai_real_da-a2_da_a2_resting_v1` | same | yes |
| `model_version` | `0.2.0` | same | yes |
| `protocol_id` | `CAI-D047-CLEVELAND-EXPLORATORY-V1` | same | yes |
| `execution_profile` | `CLEVELAND_D047_FROZEN_V1` | same | yes |
| `bundle_dir_name` | `fabricated_real_shaped_d4r1_v1` | `cai_real_cleveland_d047_20261027T070610Z_deffa577` | **no** |

So a genuine two-process run in Arena produces a real row that IBEE *rightly*
refuses to explain, because it is not the real bundle.

## The tempting wrong fixes, and why none were taken

| shortcut | why it was rejected |
| --- | --- |
| patch `BUNDLE_DIR_NAME` in the test process | the pinned pin is the integrity check; moving it is exactly the "fixture-only substitution into the presented values" Central forbids, and it would make the *evidence* a fiction |
| rewrite `bundle_dir_name` in the response | corrupts the identity binding that D4-R4 just proved |
| add a bypass flag to the adapter | new authorization surface, explicitly out of scope |
| drop the identity check | weakens an accepted scientific validator |

The adapter passes `result_view` through **unchanged**. It does not touch, coerce
or filter the identity tuple — that is the finding, not a workaround.

## What IS verified here

1. `result_view`'s key set equals IBEE's `_RESULT_KEYS` **exactly** (27 keys), so
   the pass-through is shape-compatible with a genuinely persisted real result.
2. The adapter projects the real nested provenance and snapshot shape correctly,
   including the field the snapshot does not carry (`panel_contract_sha256`).
3. The pinned package renders that real shape in `en` and `ar-EG` from a single
   projection with identical numbers, directions and relative magnitudes.
4. Patient projection stays status-only.

## What only the owner can verify

The full doctor scientific read on a **genuine** D-047 row. The procedure is in
the D5-A handoff. It requires no new code: §5d's own assessment, read through the
new route instead of the S2 detail route.

If the owner's run returns `ExplanationRefusal: result_identity_mismatch`, that is
a real defect in the candidate and must be reported back with the exact five
values. It is not expected: IBEE's pin was compared field-by-field against the
accepted D4 identity above.
