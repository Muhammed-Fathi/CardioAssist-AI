# Term 1 IBEE explanation-engine checkpoint

**Package:** `term1_explanations/`

IBEE is a deterministic, bilingual, rule-based presentation transformation for
the educational prototype. It is intentionally separate from the accepted D3
scientific adapter and from all backend, worker, AI, migration, activation,
OpenAPI, and UI code.

## Deliverables

| Requirement | Deliverable |
|---|---|
| EX01 knowledge base | `term1_explanations/knowledge_base.json`, loader, five ordered features |
| EX02 dynamic engine | `term1_explanations/engine.py` |
| EX03 bilingual NLG | `term1_explanations/message_catalog.json`, `messages.py` |
| EX04 presentation contract | `term1_explanations/schema/presentation.schema.json`, `engine.py` |
| EX05 verification | `tests/term1_explanations/test_engine.py` |
| representative fixtures | `term1_explanations/fixtures/` (fabricated doctor/patient references) |
| provenance boundary | `term1_explanations/provenance.py`, isolated `testing.py` |
| proposed Patient B (not active) | `schema/patient_b_proposed.schema.json`, `fixtures/proposed_patient_b/` |
| correctness and limits | `SCIENTIFIC_CORRECTNESS_AND_LIMITATIONS.md` |
| Arena 3/UI handoff | `INTEGRATION_HANDOFF.md` |

## Boundary

The input contract is a normalized allowlist derived upstream from an immutable
assessment snapshot, an authorized persisted scientific result projection, and
the review state. The engine checks the available binding references and
scientific shapes, but it is not an authorization mechanism. It requires
explicit synthetic educational input and keeps the D3 scientific limitations
unchanged.

Evidence is typed and fail-closed. The fixed repository fixture is
`FABRICATED_FIXTURE` and uses a separate synthetic artifact identity. Genuine
educational inference is classified only by a descriptor issued after the
trusted upstream D3 receipt/result boundary; absent provenance is
`UNVERIFIED_UPSTREAM_PROVENANCE` and withholds scientific doctor output. Caller
booleans, strings, arbitrary labels, and `REAL_CLINICAL_UNSUPPORTED` descriptors
are rejected. No runtime flag can bypass the exact production D-047 identity
checks.

`build_patient_presentation()` always returns `PATIENT_DISPLAY_UNAUTHORIZED /
STATUS_ONLY` in this checkpoint, regardless of any upstream-looking flag. It
validates only `snapshot` and `assessment`; an optional doctor-only `result` is
opaque and is not accessed or validated. The patient envelope retains the
Arena 3 binding key as `{}` but contains no assessment/result identifiers,
digests, scores, attributions, model identity, or doctor payload.
`build_doctor_presentation()` is a proposed presentation projection only; an
integration caller must perform its own persisted activation, role, assignment,
review, result-read, and D3 receipt verification before calling it with trusted
provenance.

Patient B is separately specified but not active. Its schema and richer
bilingual examples are marked `PATIENT_DISPLAY_B_NOT_AUTHORIZED` and
`SYNTHETIC_DESIGN_TEST_ARTIFACT`; they are not loaded by the current renderer.

## Verification command

```bash
python -m pytest tests/term1_explanations -q
```

No original model execution, training, external service, package installation,
or network access is needed.
