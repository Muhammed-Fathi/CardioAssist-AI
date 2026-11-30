# Static evidence package verification report

**Checkpoint:** R0/R1 documentation-only additions.
**Branch:** `arena/31c38381-cardioassist-ai`.
**Starting commit:** `0e8109f3dcffee6b4c6bfc6b6c276e7163ffea41`; commit object's parent is `5c96a2b9d5438b6600cf5eebebb70294fdeeadad`. This sandbox checkout is shallow, so `HEAD^` is not locally resolvable even though the parent ID is recorded in the commit object. Merge-base against the requested pinned baseline returns the baseline itself.
**Execution boundary:** No model training, inference, source data read, private bundle access, external evaluation or synthetic demo run was performed.

## Checks executed

| Check | Result |
|---|---|
| Starting branch / pinned baseline / commit parent | **PASS** — active Arena branch starts exactly at the pinned proposal commit; commit object records parent above; branch is shallow. |
| Worktree scope | **PASS** — eight staged additions, all under `docs/term1/ai_research_defense/`; no modified/deleted files. |
| Evidence matrix JSON | **PASS** — parsed with Python `json`; 31 unique claim IDs; all classification values belong to the declared vocabulary; every referenced evidence path exists. |
| Markdown local links | **PASS** — all relative file destinations resolve. External web citations were inherited from existing repository reference records and not fetched anew in this checkpoint. |
| HTML/offline structure | **PASS (static)** — Python `HTMLParser` parsed 28,931 characters; 20 IDs; all local links resolve; no script tags and no external assets/network references. Inline CSS/SVG only. **Not browser-rendered:** no browser engine was available in the workspace. |
| Numerical source spot-check | **PASS** — expected AUROC, average precision, accuracy, sensitivity, specificity and Brier aggregates appear in the primary committed Cleveland and UCI-412 source tables and the package tables. |
| Curve policy | **PASS** — no ROC, precision-recall or calibration curve coordinates were generated; report explains point-level data are unavailable. Figures are conceptual process diagrams or a clearly labeled reused synthetic LIME example. |
| Synthetic XAI provenance | **PASS** — LIME values and SHAP additivity summary are explicitly sourced to the committed sanitized `docs/research/ai12_1/linux-example.v1.json`, labeled fabricated/synthetic; no private background rows exposed. |
| `git diff --cached --check` | **PASS** after removing Markdown line-break trailing spaces. |
| Existing runtime/research/tests/workflow/contracts | **PASS by changed-path audit** — no existing path in those areas changed; the complete staged name list is all eight additive package files. |
| Automated test suites | **NOT RUN** — static documentation only; no regression suite was warranted or claimed. |

## Numerical provenance and limits

Historical comparison values were checked against `docs/research/gate-pt/04_d047_first_internal_results_REVIEW_DRAFT.md` §4.2 and `docs/research/gate-pt/11_two_dataset_scientific_evidence_synthesis_REVIEW_DRAFT.md` §4.5. Those source documents label the historical aggregate performance as maintainer-reported/sanitized. No original protected report, patient row, prediction vector, source file or local digest was accessed. The reported `±` is four-repeat population SD over dependent resamples of the same participants—not a confidence interval. Values were not independently recomputed from raw data.

Synthetic AI-9.1/AI-10.1 metrics were checked against their committed acceptance records, not re-run. The AI-12.1 explanation example is a committed sanitized synthetic output; use it only as software evidence. No display uses private training-derived background records.

## Research and reference caveats

- `AGENTS.md`/`docs/DECISIONS.md` currently keep D-048/M3a marked proposed/not authorized while later synthesis records maintainer-reported aggregates from a historical run. The package flags this for owner reconciliation and does not assert authorization.
- External reference pages were not independently fetched in this documentation pass. The reference index records prior repository verification level (full-text, abstract-only, official metadata/page, or repository-reported) and avoids upgrading it.
- The existing TRIPOD+AI / PROBAST+AI crosswalk remains partial; no compliance, low-risk-of-bias or clinical approval is claimed.

## NOT RUN / blocked items

Real Hungary external evaluation, real-versus-synthetic augmentation, new model-family comparison, model training/retraining, private source/bundle verification, browser-engine rendering and full regression suites were not executed. External evaluation/augmentation/model-family work remains proposal-only and requires separately approved scope. The HTML itself remains locally viewable without a server or network.
