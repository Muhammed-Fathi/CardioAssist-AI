# TERM1 A1.4-R2 Native Acceptance — 2026-12-02 (Procedure 14)

- **Status:** ADDITIVE ACCEPTANCE RECORD. A1.4-R2 (A14-R2-01 exact whole-DDL gate + dormant scaffold, bounded disposable native scope) is accepted by Central Engineering. No test rerun was performed for this record.
- **Evidence class:** native Windows (owner-executed). Linux evidence from the implementation session remains separately labelled. Neither substitutes for the other.
- **Central Engineering has NOT independently inspected the raw JUnit XML and has NOT executed the native tests.** Acceptance is based on independent source review plus the supplied owner console evidence below.
- **Failed-run records are preserved** (`TERM1_A1_2_R3_NATIVE_EXECUTION_FIXTURE_FAILURE.md`, and the Procedure 12 record in `TERM1_A1_3_A1_4_NATIVE_ACCEPTANCE_20261202.md`); nothing was deleted, rewritten or concealed.

## Procedure 14 — `14-A1.4-R2-Exact-DDL-Native-Verify.ps1`

- Host: Windows 11 build 22621 · Python 3.12.9 · SQLite 3.45.3 · NumPy 1.26.4 · SciPy 1.15.3 · Scikit-learn 1.6.1 · Joblib 1.4.2 · Threadpoolctl 3.6.0 · SQLAlchemy 2.0.55 · Alembic 1.20.0 · FastAPI 0.135.4 · HTTPX 0.28.1 · Pytest 9.0.3.
- `REAL_CANDIDATE_RUNTIME=PASS` · `BACKEND_TEST_IMPORTS=PASS` · `pip check` PASS · `SAFE_OS_TEMP_PARENT=PASS`.
- Exact reviewed **ten-path** candidate inventory verified. **No migration changes.** Exact HEAD/tree preserved; worktree clean before and after execution; original ML and combined test-environment package inventories unchanged.
- Checkout root: `E:\CardioAssist-A1-Windows-4d1b7a8` (branch `arena/86a17d3f-cardioassist-ai`).

Exact test selection (5 modules):

- `tests/backend/c2/test_a1_4_dormant_scaffold.py`
- `tests/backend/c2/test_a1_4_revision08_invariants.py`
- `tests/backend/c2/test_c2_migration_08.py`
- `tests/backend/c1/test_c1_migrations.py`
- `tests/backend/test_persistence.py`

Observed outcome: **90 passed, zero failures, zero errors, zero skips, exit 0, 47.36 s.**

- Evidence directory: `E:\CardioAssist-A1-R2-Lab\a14r2-native-20261202-075256-06fe82bd`
- JUnit: `A1_4_DISPOSABLE.xml` · reported SHA-256 `7934cfeb80061e0d28f084bf1e70f4716f92da77ffb028b354714b0e1c9803cc`
- Interpreter (combined, test-only): `E:\CardioAssist-A1-R2-Lab\a13r3-combined-20261202-061948-d965583d\venv\Scripts\python.exe`
- Combined package inventory SHA-256 `a9a2ce76469bfbfafe345d150858fbab1fb7037ca02bd2c3a7511de24ded6e74` (unchanged), ML inventory SHA-256 `2c129b14da9946d6ff3637012ae118be2a59d6417d16748e644ac2dd82764130` (unchanged).
- The prior 135-pass A1.3 native JUnit (`6dce0962…`) and the 82-pass A1.4-R1 JUnit (`f0c17618…`) were hash-verified again and are preserved.

## Governance consequences (exact)

- `A14_R2_01 = ACCEPTED_CLOSED`
- `A1_4_DORMANT_SCAFFOLD = ACCEPTED_NATIVE_DISPOSABLE`
- `A1_4_TRANSACTION_ENGINEERING = INCOMPLETE` → focused correction REQUIRED (see `TERM1_A1_4_SYNTHETIC_TRANSACTION_ENGINEERING_20261202.md` and `tests/backend/term1_c2/test_a1_4_synthetic_publication.py`).
- A1_3 native acceptance (135 passed, 64.96 s) and A1.4-R1 native corroboration (82 passed, 42.26 s) stand unchanged.
- The 90-pass Procedure 14 selection OVERLAPS the earlier 82-pass A1.4 selection; it is **not** 90 entirely new tests. Latest successful A1.3 and A1.4 selections total **225 passes across their respective runs and reviewed revisions**. Count-inflation is never claimed; on any discrepancy the observed numbers stand.
- Do not re-run the accepted 90-test native selection without a concrete affected-source reason. A14-R2-01-affecting source changes require native re-corroboration; documentation-only changes never trigger a rerun.
- The completion/publication synthetic harness and its SQLite locking semantics are a different, Linux-verified scope; no native claim is made for them here.

## Standing exclusions

No owner/production database was accessed. `tr_result_insert_forbidden` remains in force in the migrated application database. No migration, no activation, no operational publication, no clinical claim, no merge. `G1` remains `NOT_RATIFIED`; `G2` remains `NOT_AUTHORIZED`. `HISTORICAL_ADMISSION=CLOSED`.
