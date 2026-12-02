# Term 1 — A1.3 native acceptance and A1.4 native corroboration — owner-native evidence records (2026-12-02)

- **Status:** additive evidence record. It performs nothing and authorizes nothing. Central Engineering records owner-supplied console evidence and an owner-side XML/hash revalidation; Central Engineering has NOT directly inspected the raw JUnit XML files and has NOT executed the Windows tests.
- **Branch / HEAD / tree under which both runs occurred:** `arena/86a17d3f-cardioassist-ai` at `d842b0439d887b248e5514cec9063180b8d58e78`, tree `bd37124ab9cbcf08cb1ef572563566fd07824094`. Remote branch confirmed at this exact candidate by Central Engineering.
- **Arena 2 remains parked** at `625ef92c85b580bef4a62014e03c5337fbfb7ef7`.
- **Evidence classes remain separate:** Linux 3.11.2 development runs are not native Windows / Python 3.12.9 evidence; this document records only the Windows native class.
- **Not in scope:** operational inference acceptance, historical artifact acceptance, OS-level two-account custody evidence for the scientific worker, A1.4 exact dormant-schema source acceptance (pending the A14-R2-01 correction).

## Measured environment (both runs)

Windows 11, build 22621 · Python 3.12.9 · SQLite 3.45.3 · NumPy 1.26.4 · SciPy 1.15.3 · Scikit-learn 1.6.1 · Joblib 1.4.2 · Threadpoolctl 3.6.0 · SQLAlchemy 2.0.55 · Alembic 1.20.0 · FastAPI 0.135.4 · HTTPX 0.28.1 · Pytest 9.0.3 · `pip check` PASS · original ML environment package inventory unchanged · combined test environment package inventory unchanged · exact HEAD/tree preserved · worktree clean.

## Procedure history (failures recorded additively, verbatim-accurate)

1. **Procedure 11** — backend import preflight failed: SQLAlchemy was absent from the accepted ML-only environment. **No tests executed.**
2. **Procedure 12** — the combined environment was assembled; A1.3 ran and passed (135 tests). A1.4 then stopped after **15 passes and one failure** because the pytest base directory was **outside the Windows OS temporary-directory boundary**. The failing invocation is preserved; the failed A1.4 JUnit report SHA-256 is recorded below.
3. **Procedure 13** — reused the combined environment **unchanged**, validated the previously produced evidence (XML and hash) without rerunning passing tests, selected a **fresh directory strictly under the real Windows OS temporary directory**, and passed all **82** A1.4 tests.

Previous failed A1.4 JUnit SHA-256 (recorded exactly as reported by the owner; not re-derivable by Central Engineering): `261e8a7c7640822c6fd79eef86699ed299bb63d32d3250c7ddebF98bbc18e9fc`

**Do not delete, rewrite or conceal this failure evidence.** It is retained as a first-class record. The remediation was a corrected pytest base location, never a test relaxation and never a weakening of the Windows ACL temporary-directory helper.

## A1.3 native acceptance

- Evidence directory: `E:\CardioAssist-A1-R2-Lab\a13r3-combined-20261202-061948-d965583d`
- Result: **135 passed, zero failures, zero errors, zero skips, exit 0, 64.96 seconds.**
- Reported JUnit SHA-256: `6dce0962a155791d1de5ddd348721d93535ba1c3eb1a45fcb564485f01ab5a0d`
- This report's SHA-256 and JUnit totals were revalidated on the owner machine by procedure 13.
- Central Engineering accepts A1.3 within the bounded synthetic process/transport integration scope.

**`A1_3=ACCEPTED_NATIVE_SYNTHETIC_INTEGRATION`**

This is not operational inference acceptance, historical artifact acceptance or OS-level two-account custody evidence for the scientific worker.

## A1.4 native corroboration

- Evidence directory: `E:\CardioAssist-A1-R2-Lab\a14r1-retry-20261202-062658-9fb5bf45`
- Result: **82 passed, zero failures, zero errors, zero skips, exit 0, 42.26 seconds.**
- Reported JUnit SHA-256: `f0c176189853d5b86100dc3e06d493203e2a7040245a005858ef7a03b17cedf1`
- All tests operated on **disposable fabricated databases**.
- The Windows temporary-directory protection remained **enabled** (never weakened).

**`A1_4_NATIVE_DISPOSABLE_CORROBORATION=PASS`**

Exact dormant-schema source acceptance remains pending the A14-R2-01 correction.

## Aggregate successful selections across the two runs

**217 passed.**

Acceptance is based on the supplied owner console evidence, the owner-side XML/hash revalidation and independent source review. Central Engineering has not directly inspected the raw JUnit XML files or executed the Windows tests.

## Combined test environment (test-only)

- Actual test interpreter: `E:\CardioAssist-A1-R2-Lab\a13r3-combined-20261202-061948-d965583d\venv\Scripts\python.exe`
- Combined package inventory SHA-256: `a9a2ce76469bfbfafe345d150858fbab1fb7037ca02bd2c3a7511de24ded6e74`
- Original ML package inventory SHA-256: `2c129b14da9946d6ff3637012ae118be2a59d6417d16748e644ac2dd82764130`

The combined environment is **test-only**. Do not reinterpret it as the deployed production worker environment.

## Procedure corrections (this revision)

1. Native procedures now describe the actual checkout root `E:\CardioAssist-A1-Windows-4d1b7a8`; no additional `CardioAssist-AI` directory is appended. In particular `docs/term1/TERM1_A1_3_NATIVE_SELECTION.md` is corrected.
2. Future backend-integrated native tests must use the reviewed combined test environment and a fresh pytest base **strictly within the OS temp directory** whenever the existing Windows ACL helper requires it.
3. The ACL helper is never weakened.
4. No A1.1, A1.2 or A1.3 native rerun solely for documentation changes.

## Governance (as of this record)

`A1_1=ACCEPTED_SYNTHETIC_NATIVE` · `A1_2_NATIVE_SYNTHETIC=ACCEPTED` · `A1_3=ACCEPTED_NATIVE_SYNTHETIC_INTEGRATION` · `A1_4_NATIVE_DISPOSABLE_CORROBORATION=PASS` · `A1_4_DORMANT_SCAFFOLD=EXACT_DDL_CORRECTION_PENDING` · `A1_4_TRANSACTION_ENGINEERING=AUTHORIZED_SYNTHETIC_HARNESS_ONLY` · `CONTEMPORARY_ADMISSION=DESIGN_COMMISSIONED` · `G1=NOT_RATIFIED` · `G2=NOT_AUTHORIZED` · `HISTORICAL_ADMISSION=CLOSED` · `HISTORICAL_MARKER_PROVENANCE=UNRESOLVED` · `HISTORICAL_PRODUCER_VERSIONS=UNPROVEN` · `HISTORICAL_REPRODUCIBILITY=UNPROVEN` · `A1=INCOMPLETE` · `A2=NOT_RUN` · `A3=NOT_AUTHORIZED` · `B=NOT_AUTHORIZED` · `C3=READINESS_ONLY`
