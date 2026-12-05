# D5-B — smallest versioned correction for S2 response-contract consistency

**Status: PROPOSED. The frozen contract is NOT modified by D5-B.**
`shared/contracts/term1/schemas/term1_assessment_get_response.schema.json` and
`delivery/term1-shell/openapi.json` remain byte-identical to the accepted state
(sha1 `553b4a405c8914029768835760852d75b9060017`).

---

## 1. The measured drift

The frozen S2 response schema declares:

| element | frozen contract | live behaviour |
| --- | --- | --- |
| `status` | `INPUT_VALIDATED`, `INFERENCE_RUNNING`, `INFERENCE_UNAVAILABLE`, `INFERENCE_ABSTAINED`, `INFERENCE_ERROR` | also produces **`PENDING_REVIEW`** — the completion lifecycle's landing state (`constants.ASSESSMENT_PENDING_REVIEW`) |
| `review_version` | `{"type":"integer","minimum":0}`, **non-nullable** | always an int ≥ 0 — **no drift** |
| `research_output` | `{"type":"null"}`, and in `required` | always `null` on the S2 route — **no drift** |
| property set | 21 properties, `additionalProperties: false` | exactly the same 21 keys — **no drift** |

So the drift is **one value in one enum**. Everything else Central's directive
anticipated as suspect turns out to be consistent: `review_version` is never null,
`research_output` really is always null on S2, and the key set matches exactly.

## 2. Why D5-A did not need to touch it

D5-A added a **separate** route,
`GET /v1/doctor/assessments/{id}/scientific-read`, rather than widening S2. That
keeps the accepted response contract untouched and avoids publishing a second
competing scientific-result contract — the endpoint is documented as reading
`actual_integration.result_view` unchanged.

The consequence, stated plainly: **the S2 schema still cannot describe an
assessment that has landed at `PENDING_REVIEW`.** A frontend validating strictly
against it would reject a legitimate live response today. That is a pre-existing
defect, not one D5-A introduced.

## 3. The smallest correction

Add exactly one string to the `status` enum:

```diff
   "status": {
     "type": "string",
     "enum": [
       "INPUT_VALIDATED",
       "INFERENCE_RUNNING",
+      "PENDING_REVIEW",
       "INFERENCE_UNAVAILABLE",
       "INFERENCE_ABSTAINED",
       "INFERENCE_ERROR"
     ]
   }
```

and one sentence to the schema `description` recording that `PENDING_REVIEW` is
the completion lifecycle's terminal landing state, reached **before** any doctor
review, with `review_state = NOT_REVIEWED` and `review_version = 0`.

Nothing else changes: no property added, no type widened, no `required` entry
moved, `additionalProperties` stays `false`, `research_output` stays
`{"type":"null"}`.

## 4. Versioning and rollout

The schema is a versioned artifact under a frozen contract, so this must be an
**additive amendment with a recorded revision**, not an in-place silent edit:

1. bump the contract's recorded version marker;
2. regenerate `delivery/term1-shell/openapi.json` and re-record its sha1;
3. update the three guarding assertions —
   `tests/backend/c2_core/test_c2_openapi.py:158,259,316` and
   `tests/backend/c2_core/test_c2_services.py:1138,1164`;
4. keep the change strictly additive so existing consumers validating the old
   enum continue to accept every previously valid document.

**Risk of the change:** nil for existing consumers — an enum member added is
backward-compatible for producers and for validators (any document valid before
is still valid; documents previously rejected now pass).

**Risk of NOT changing it:** a strict frontend drops every completed assessment,
i.e. the entire post-inference UI. That is the concrete cost of leaving it.

## 5. What D5-B did instead of guessing

A test pins the *current* facts so the drift cannot silently change, and so the
correction lands deliberately:

```
tests/backend/c3/test_d5_a_scientific_read.py
```

asserts the doctor projection key set matches the frozen schema exactly, while
the new endpoint owns the scientific payload. `S2_CONTRACT_CORRECTION_PROPOSAL`
stays a proposal until Central arbitrates the versioning.

## 6. Recommendation

Approve the one-line enum addition under a numbered contract revision. It is the
smallest change that makes the frontend contract true, it is strictly additive,
and it does not disturb the S2/doctor-read split D5-A established.
