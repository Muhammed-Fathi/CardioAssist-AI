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
| representative fixtures | `term1_explanations/fixtures/` |
| correctness and limits | `SCIENTIFIC_CORRECTNESS_AND_LIMITATIONS.md` |
| UI handoff | `INTEGRATION_HANDOFF.md` |

## Boundary

The input contract is a normalized allowlist derived upstream from an immutable
assessment snapshot, an authorized persisted scientific result projection, and
the review state. The engine checks the available binding references and
scientific shapes, but it is not an authorization mechanism. It requires
explicit synthetic educational input and keeps the D3 scientific limitations
unchanged.

`build_patient_presentation()` always returns `PATIENT_DISPLAY_UNAUTHORIZED /
STATUS_ONLY` in this checkpoint, regardless of any upstream-looking flag. The
engine has no authorization flag to trust. `build_doctor_presentation()` is a
proposed presentation projection only; an integration caller must perform its
own persisted activation, role, assignment, review, and result-read checks
before calling it.

## Verification command

```bash
python -m pytest tests/term1_explanations -q
```

No original model execution, training, external service, package installation,
or network access is needed.
