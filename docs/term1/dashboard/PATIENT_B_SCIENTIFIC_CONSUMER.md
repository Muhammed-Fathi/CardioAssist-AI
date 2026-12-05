# Patient scientific read (IBEE-R2 Patient B) — final consumer handoff

**Status:** consumer implemented end to end; route **not served** by the pinned D5-D
inventory. `MERGE=HOLD`.
**Owner of the remaining work:** D5-D backend (one route), then Central
authorization of patient-facing science.

All captures in `evidence/patient_b_v2/` are **mock/test verification** against
`tests/term1_dashboard/mock_d5c.py`. Nothing here is a live model result, a real
OCR acceptance, or an operational Patient B authorization.

---

## 1. The route the consumer expects

```
GET /v1/me/assessments/{assessment_id}/scientific-read?language=en|ar-EG
Authorization: Bearer <patient session>
X-Contract-Version: v1
```

`language` defaults to `en`. The **body is the presentation document itself** —
there is no wrapper object, no `data`, no `result`.

| Capability | State | Method | Path |
| --- | --- | --- | --- |
| `patient.scientific_read` | `PENDING_D5_D` | `GET` | `/v1/me/assessments/{assessment_id}/scientific-read` |

`PENDING_D5_D` means: Central authorized the *shape* for implementation
preparation; the pinned D5-D inventory (`openapi.py`, `SERVED_OPERATIONS` =
LEGACY + C1 + C2 + C3) does not contain the route. The client therefore sends
**no request** and the patient workspace stays status-only. The capability is
declared in `CAPABILITY_ORDER` and in `D5C_DEPENDENCIES`, and
`tests/term1_dashboard/test_transport_contract.py` pins both facts.

## 2. The two permitted answers

`views/patient_science.py::classify` accepts exactly two shapes and refuses
everything else. It is the only place that decides, and it decides solely from
the served bytes.

### A. The existing status-only patient presentation

`cardioassist.term1.explanation_presentation/v1` with `role: "patient"` — the
second schema from the same pin
(`term1_explanations/schema/presentation.schema.json`, blob `92e5957b…`, sha256
`d3360eb1…`, vendored beside the patient-B schema).

```json
{
  "schema_version": "cardioassist.term1.explanation_presentation/v1",
  "language": "en", "direction": "ltr",
  "knowledge_base_version": "cardioassist.term1.explanation_knowledge_base/v1",
  "message_catalog_version": "cardioassist.term1.explanation_messages/v1",
  "role": "patient",
  "assessment": { "status": "PENDING_REVIEW", "reason_code": null,
                  "review": { "state": "NOT_REVIEWED", "version": 0, "text": "..." } },
  "binding": {},
  "source": { "kind": "synthetic_demo_patient_manual", "mode": "manual",
              "synthetic_demo": true, "text": "...", "ocr_is_not_clinician_verified": false },
  "fixture_notice": "...", "content_review_notice": "...",
  "presentation_status": "PATIENT_DISPLAY_UNAUTHORIZED",
  "patient_display_state": "STATUS_ONLY",
  "status": { "code": "PENDING_REVIEW", "text": "...", "assessment_status": "PENDING_REVIEW",
              "evidence_classification": { "class": "...", "trusted_upstream": true, "basis": "..." } },
  "feature_explanations": [],
  "overall_explanation": null, "scientific": null, "result_binding": null,
  "notices": ["..."]
}
```

Rendered as status + review state only. No score, no card, no direction.

**Shape A is validated as strictly as shape B.** IBEE-R2's own schema already
forces the redaction for a patient — an empty `binding`, zero
`feature_explanations`, and a null `scientific` / `overall_explanation` /
`result_binding` — so a status-only document that smuggles a score, a card or a
binding id cannot pass. A **doctor** projection of the same schema is refused
outright: it carries the identifiers a patient must never see
(`test_a_doctor_projection_is_never_rendered_as_a_patient_view`).

### B. `cardioassist.term1.explanation_patient_b/v2`

```json
{
  "schema_version": "cardioassist.term1.explanation_patient_b/v2",
  "presentation_status": "PATIENT_B_SCIENTIFIC_RESEARCH_PRESENTATION",
  "patient_display_state": "SCIENTIFIC_RESEARCH_ONLY",
  "role": "patient",
  "language": "en", "direction": "ltr",
  "knowledge_base_version": "cardioassist.term1.explanation_knowledge_base/v1",
  "message_catalog_version": "cardioassist.term1.explanation_messages/v1",
  "research_score": { "value": 0.0, "scale": {...}, "interpretation": "...", "accessible_explanation": "..." },
  "overall_explanation": { "text": "...", "contributor_summary": [ ... ], "attribution_boundary": "..." },
  "feature_cards": [ /* exactly 5, in order age, sex, cp, trestbps, restecg */ ],
  "limitations": ["..."],
  "lime": { "availability": "CERTIFIED|WITHHELD_QUALITY_NOT_MET", "status_text": "...", "weights_exposed": false },
  "provenance": { ... }, "source": { ... }, "doctor_review": { ... },
  "semantic_parity": { ... }, "attribution_semantics": { ... }, "notices": ["..."]
}
```

Both schemas are **byte-identical copies** of IBEE-R2
`7cc7e50782b8ea90198fa4d765d3bdf761ac51f8:term1_explanations/schema/patient_b.schema.json`
(tree `c527c910…`, blob `9447080f…`, sha256 `4b2e7e31…`), vendored at
`term1_dashboard/data/ibee/patient_b_v2/patient_b.schema.json` with provenance in
the sibling `SOURCES.json`. A divergence fails
`test_patient_b_consumer.py::test_vendored_schema_is_the_pinned_ibee_r2_blob`.

## 3. What is rendered (and from where)

Everything below is printed from the document. The only client-side
transformation is formatting a served number for display (`_format_score` keeps
the served digits; it does not round, rescale or recompute).

- 0–1 research score, its `scale` (`zero_to_one_research_score`, 0–1),
  `RESEARCH_ONLY_NOT_INDIVIDUAL_CLINICAL_RISK`, and the accessible explanation.
- The overall explanation verbatim, plus the served `contributor_summary`
  (feature / direction / rank) and the attribution boundary sentence.
- All five feature cards: label, `what_this_feature_means`, submitted value with
  unit or verified category, missing reason when absent, provenance
  (manual/OCR), medical meaning, cardiovascular relevance, model contribution
  (`direction`, `direction_text`, `relative_magnitude`,
  `relative_absolute_attribution_share`, rank, tie group, strength,
  `relative_share_text`, the share definition), per-card limitations and
  knowledge references.
- LIME availability and `weights_exposed`, never weights.
- Provenance block, source mode, `ocr_is_not_clinician_verified`,
  `clinical_use_status`, and the doctor review state + version.
- Semantic parity status and every served notice.

**Never shown to a patient:** raw model scores, calibrated log-odds, signed SHAP
values, model identity/version, protocol or execution profile, bundle names,
result/snapshot hashes, assessment/attempt/execution ids, activation or fixture
status, authorization metadata, doctor or patient ids, training background,
diagnostic thresholds, risk bands, personal risk percentages, future-event
probabilities, calibration metadata.

Two of those are enforced structurally: the schema's `additionalProperties:
false` rejects any document carrying them, and
`test_the_screen_module_references_no_threshold_or_probability_vocabulary` keeps
risk-band vocabulary out of the renderer entirely.

## 4. Refusals — fail closed, expose nothing

`classify` returns `KIND_REFUSED` with one of these codes, each with its own
sentence on screen and **no** scientific content:

| Code | Cause |
| --- | --- |
| `not_served` | the backend answers 404 `not_served` for the route |
| `unauthenticated` | 401 — session invalid; nothing is retried |
| `forbidden` | 403 — the backend refused this patient |
| `not_found` | 404 for the assessment |
| `upstream_unavailable` | 5xx or an unreachable backend |
| `malformed_json` | 2xx with a body that is not JSON |
| `not_an_object` | a JSON body that is not an object |
| `unknown_schema_version` | a `…patient_b/` version this client does not implement |
| `schema_invalid` | fails the pinned schema; the detail names a location only |
| `unexpected_presentation` | a shape that is neither of the two permitted ones |

No fixture, cached value, last-known score or design-study document is ever
substituted (`patient.science.no_fallback` says so on screen).
`test_patient_science_ui.py` asserts that for every mode.

## 5. Authorization boundary

- The backend response alone decides. There is no role switch, query parameter,
  local flag or client setting that turns status-only into science
  (`test_no_client_setting_can_grant_patient_science`).
- The one non-permission is a **route-presence probe**:
  `state.PATIENT_SCIENCE_PROBE_KEY` (session key) or
  `CARDIOASSIST_PATIENT_SCIENCE_ROUTE=1` (environment). It only lets the pending
  screen reach the wire on a backend that has the route; every answer still goes
  through `classify`, and a 404 still renders `not_served`. The shipped default
  is **off**: the dashboard sends nothing.
- The design-only Patient B study stays separate from operational rendering: it
  is not a route, is not read by this consumer, and no code path can serve it.
- Doctor sessions have no patient-science navigation at all
  (`test_a_doctor_session_sees_no_patient_science_screen`).

## 6. OCR-confirmed client flow

Contract (pinned D5-D, `term1_assessment_create_request.schema.json`):

```json
{
  "contract_version": "v1",
  "assignment_id": "<uuid>",
  "health_profile_id": "<uuid>",
  "panel_id": "da_a2_resting_v1",
  "panel_version": "1.0.0",
  "input_mode": "ocr_confirmed",
  "ocr_source": { "document_id": "<uuid>", "extraction_id": "<uuid>", "extraction_version": 1 }
}
```

- **`panel_input` is absent**, not null: the backend re-reads the five values
  from the confirmed extraction, so a caller cannot substitute manual values and
  the run cannot be relabelled manual.
- `extraction_version` is the persisted version from the confirmation response,
  forwarded verbatim.
- The client refuses a body that adds any feature value beside the identities
  (`ocr_source carries identities only, never feature values`).
- Manual intake is untouched: `input_mode="manual"` carries `panel_input` and a
  body with `ocr_source` is rejected.
- The ordinary deployment has **not** granted OCR scope, so the endpoint answers
  `403 ocr_inference_not_authorized`. The screen renders that refusal as it
  arrives (`connected.ocr_assessment.refusal_note`), and the manual path stays
  available.

UI: the documents screen shows the confirmed extraction's identities and a
"Submit as OCR-confirmed" action (`connected.py::_ocr_confirmed_panel`). Nothing
is enabled by the client.

## 7. Verified backend routes this consumer relies on (all `SERVED`)

`auth.login`, `auth.me`, `auth.logout`, `health_profile.read`,
`assessments.list` (`GET /v1/me/assessments`), `assessments.read`
(`GET /v1/assessments/{id}`), `assessments.poll`, `documents.upload`,
`documents.extract`, `documents.extraction`, `documents.confirm`,
`doctor.scientific_read`, `doctor.review`, `doctor.follow_up`,
`doctor.review_queue`, `notifications.*`, `history.*`.

Blocked / pending, unchanged: `assessments.create_ocr` (`BLOCKED_BY_SCOPE`),
`ocr.to_inference` and `patient_b.display` (`PENDING_D5C`),
`patient.scientific_disclosure` (`PENDING_D5C`), and now
`patient.scientific_read` (`PENDING_D5_D`).

## 8. Backend dependency, precisely

D5-D must, to make `patient.scientific_read` servable:

1. add the route to `SERVED_OPERATIONS` and to the pinned OpenAPI inventory;
2. project the caller to `patient` and answer for that patient's own
   assessments only, using the same non-enumerating 404 discipline;
3. emit exactly one of the two documents above — the ordinary status-only
   projection, or a validated
   `cardioassist.term1.explanation_patient_b/v2` built by IBEE-R2 (the client
   will not build it);
4. keep every forbidden key off the wire (the client's schema rejects them, but
   the backend must not emit them at all);
5. grant `EXC-TERM1-OCR-DEMO-V1` narrowly if OCR-confirmed assessments are to be
   accepted, and keep `403 ocr_inference_not_authorized` until then.

When (1)–(3) land, flip the capability from `PENDING_D5_D` to `SERVED` and set
`CARDIOASSIST_PATIENT_SCIENCE_ROUTE=1` in the deployment. Nothing else in the
client changes.

## 9. Tests

| File | What it pins |
| --- | --- |
| `test_patient_b_consumer.py` (35) | both vendored schemas' identity, the two shapes, smuggling attempts, every refusal, no client-side recomputation, capability state |
| `test_patient_science_ui.py` (16) | the real Streamlit screen: five cards in EN and ar-EG, RTL, status-only, six refusal modes, language switch submits nothing, role isolation |
| `test_ocr_confirmed_flow.py` (14) | the XOR body, identity-only `ocr_source`, version forwarding, the live 403 |

Full suite: **397 passed** in `tests/term1_dashboard` (332 before this task).

## 10. Handoff: React and Flutter

Both clients need the same five pieces, and **no** scientific logic:

1. **Call the route** with the patient session, `language` from the UI locale,
   and no other parameters. Treat a 404 as "not served", not as an error.
2. **Branch on presence, not on a flag:** if the body carries
   `schema_version == "cardioassist.term1.explanation_patient_b/v2"`, validate it
   against the pinned schema and require
   `presentation_status == PATIENT_B_SCIENTIFIC_RESEARCH_PRESENTATION` and
   `patient_display_state == SCIENTIFIC_RESEARCH_ONLY`. If it carries
   `patient_display_state == "STATUS_ONLY"`, render status. Anything else is a
   refusal with no content.
3. **Render fields verbatim.** Format numbers for display only. Never sum,
   rank, rescale, or infer a direction.
4. **Refuse loudly and emptily.** One sentence per refusal reason, and an
   explicit "nothing is substituted" line. No placeholder score, no skeleton
   with numbers, no cached previous document.
5. **Never add a toggle.** No "show science" switch, no role override, no query
   parameter. If a reviewer asks for one, the answer is the backend.

React: a `usePatientScience(assessmentId, language)` hook returning a
discriminated union `{kind: 'scientific' | 'status_only' | 'refused'}`; validate
with Ajv against the vendored schema file. Flutter: a sealed class
`PatientScienceState` with `Scientific(document)`, `StatusOnly(...)`,
`Refused(code)`; validate with `json_schema2` or hand-rolled structural checks
against the same file. Both share the vendored
`patient_b.schema.json` — copy it; do not retype it.
