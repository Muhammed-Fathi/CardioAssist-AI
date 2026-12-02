# Term 1 A1.2-R4 — Native Windows owner-local synthetic verification ACCEPTANCE (durable record)

- **Record:** `A1_2_NATIVE_SYNTHETIC=ACCEPTED`
- **Recorded:** 2026-12-01 (UTC) by Central Engineering, on evidence supplied by the owner
- **Repository:** `Muhammed-Fathi/CardioAssist-AI`
- **Execution branch:** `arena/86a17d3f-cardioassist-ai`
- **Accepted HEAD:** `9f25bd73c364f111369841b62f129ff0bd0f06fe`
- **Accepted tree:** `c869c03b71020b1ad99b0233ee1456cf1d9d08e8`
- **Worktree at acceptance:** CLEAN (`git status --porcelain --untracked-files=all` empty)
- **Base at branch start of the R4 work:** `a7aefa072a702944b47e0341ece02dccfe65766d`
- **A1 overall:** `A1=INCOMPLETE` (unchanged)
- **Historical marker provenance:** `UNRESOLVED` (`SYNTHETIC_FIXTURE_ONLY_HISTORICAL_UNRESOLVED`) (unchanged)
- **Historical artifact admission / real deserialization:** `CLOSED` (unchanged; no code gate was modified)
- **A2:** `NOT_RUN` (unchanged) · **A3:** `NOT_AUTHORIZED` · **B:** `NOT_AUTHORIZED` · **C3:** `READINESS_ONLY`
- **No historical bundle, key or private evidence was accessed for this acceptance or for recording it.**

This record is **additive**. The A1.2-R3 owner-native failure record
(`TERM1_A1_2_R3_NATIVE_EXECUTION_FIXTURE_FAILURE.md`), the A1.2-R2 verification architecture
document and every earlier failure/correction note are preserved verbatim; they describe the state at
the time they were written and are not rewritten by this acceptance. The earlier status field
`A1_2=NATIVE_VERIFICATION_BLOCKED_FIXTURE_SETUP` in
`TERM1_A1_2_CONDITIONAL_HISTORICAL_BUNDLE_VERIFICATION.md` is superseded by this record (that
document's status header was updated accordingly at this revision, additively). R1–R4 and the
A1.1-R2 native gate are not reopened by this record and must not be re-run absent a specific,
new regression reason.

---

## 1. Scope of the acceptance

Acceptance is limited to the **A1.2-R4 native Windows owner-local synthetic verification selection**
for fabricated synthetic fixtures, executed by the owner on the isolated Windows workstation with the
reviewed Python 3.12.9 candidate interpreter. It is not a clinical validation, not a historical
artifact verification, not an admission, not A2, not A3, not B, and not a merge authorization.

## 2. Owner-native evidence relied on by Central Engineering

Evidence was supplied to Central Engineering by the owner (console record and artifact locations);
the raw JUnit XML was **not** independently inspected by Central Engineering for this acceptance.

- Windows 11, build **22621**
- Python **3.12.9**; imported versions: NumPy **1.26.4**, SciPy **1.15.3**, scikit-learn **1.6.1**,
  joblib **1.4.2**, threadpoolctl **3.6.0**
- `REAL_CANDIDATE_RUNTIME`: **PASS**
- `pip check`: **PASS** ("No broken requirements found.")
- **Native acceptance selection** (`tests/experiments/test_term1_native_candidate_runtime.py`):
  **5 passed, 0 failed, 0 errors, 0 skipped — 5.26 s — exit 0**
- **Portable module + preservation** (`tests/experiments/test_term1_conditional_historical.py` and
  the preservation selection): **101 passed, 0 skipped, 55.58 s** in the owner-native run
- **Aggregate native-native + preservation outcome: 106 passed**
- HEAD/tree at execution: `9f25bd73c364f111369841b62f129ff0bd0f06fe` /
  `c869c03b71020b1ad99b0233ee1456cf1d9d08e8` — unchanged by the run
- Evidence directory (owner machine): `E:\CardioAssist-A1-R2-Lab\a12r4-20261201-194440-7fe4c98b`
- Native JUnit SHA-256: `6949f066bbcebda71f4e3f13ee52256e82c791e04dccef5e79ffd60a10e1a08c`
- Portable JUnit SHA-256: `0765929641e1068acdf874ae4596a695ff06eebb357940ffd66b466af7b188be`

For clarity on the portable module itself: on Linux 3.11.2 it is
`77 passed, 5 skipped` by design (the native module skips off-candidate); on the native
3.12.9 candidate it is **77 passed, 0 skipped** (the 5 native-only tests mount the same module
import graph). Combined with the native selection: **82 passed, 0 skipped** — verified by the
owner-native execution above. A Linux 3.11.2 run is a separate evidence class and never substitutes
for, and never purports to be, native-Windows or Python 3.12.9 evidence.

## 3. What this acceptance does NOT establish

- Historical marker provenance remains `UNRESOLVED`.
- Historical producer versions remain `UNPROVEN`; historical reproducibility remains `UNPROVEN`.
- Historical artifact admission remains `CLOSED`; the production gates in
  `term1_ai_worker/verify_local_bundle.py` (`producer_compatibility_unproven`,
  `deserialization_custody_unproven`, `verified_byte_loader_not_implemented`) are unchanged.
- Oracle/deserialization of the historical bundle was never performed; A2 remains `NOT_RUN`.
- No real inference was activated; the operational backend and worker remain disabled and every
  live request to the worker ends in `real_ai_not_authorized`; no patient-visible score display
  is authorized; no clinical deployment claim is made; no repository merge is authorized.

## 4. Consequences

- `A1_2_NATIVE_SYNTHETIC` moves to `ACCEPTED` for the bounded synthetic scope above.
- `A1_2` is considered acceptance-complete for the native synthetic-scope component only; the
  historical conditional architecture remains ready for independent review and nothing else.
- The owner decision of record `CONTEMPORARY_ADMISSION=DESIGN_COMMISSIONED`
  (`docs/term1/TERM1_A1_2_R2_CONTEMPORARY_ADMISSION_OWNER_DECISION.md`) governs the next step:
  **design work only**. Authorizing any contemporary admission execution against the real bundle,
  any A2 procedure, or any historical deserialization requires a further, explicit owner grant
  after independent design review.
- A1.3 (disabled AI/backend integration — synthetic-only) proceeds as separately authorized.
- Historical admission remains `CLOSED`; A2 remains `NOT_RUN`; A3 remains `NOT_AUTHORIZED`.
