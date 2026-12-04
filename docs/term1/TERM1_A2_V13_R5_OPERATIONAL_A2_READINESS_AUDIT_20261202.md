# TERM1 A2 — V13-R5 OPERATIONAL A2 READINESS AUDIT

**Status:** AUDIT COMPLETE — the remaining work is provisioning, not engineering
**Branch:** `arena/b7a7d9ec-cardioassist-ai`
**Audited executable HEAD:** `3f141524935dfa8d321b21e7d32acdb9ded0d029`
**Scope:** bounded, read-only source and documentation audit
**Date:** 2026-12-02

```
OPERATIONAL_READINESS_AUDIT=COMPLETE_OR_EXPLICIT_BLOCKER
REAL_A2=NOT_RUN
OPERATIONAL_AUTHORITY_PROVISIONING=NOT_AUTHORIZED
ORIGINAL_ARTIFACT_ACCESS=NOT_AUTHORIZED
ORIGINAL_ARTIFACT_EXECUTION=NOT_AUTHORIZED
GENUINE_EVIDENCE_ISSUANCE=NOT_AUTHORIZED
```

This audit is read-only. No file under `term1_ai_worker/` or `tests/` was modified, no key
was generated, no private material was read, and no operational entry point was executed.

---

## 0. The audit's headline finding

**The operational A2 mechanism is complete and contract-verified. What is missing is
operational material and one production entry point — not cryptography, not containment,
not the ledger.**

Three findings deserve to be stated before the matrix, because they change what "ready"
means:

1. **The genuine path exists as a library function, not as a command.**
   `empirical_runner.run_empirical_verification` is documented in its own docstring as
   *"the same function is the genuine path once an operational boundary exists"*, and it
   drives authorization → reservation → protected native execution → cleanup → evidence →
   review. There is **no CLI, no `main()`, and no orchestration module** for the genuine
   route: `grep -ln "def main\|argparse"` over `empirical_authority.py`,
   `empirical_runner.py`, `empirical_issuance.py`, `empirical_authorization.py` and
   `empirical_verification.py` returns nothing. The owner-facing CLI
   (`empirical_campaign.main`) runs the **fabricated** campaign only.

2. **`OPERATIONAL_BOUNDARY` has no production setter.**
   `empirical_candidate.py:700` declares `OPERATIONAL_BOUNDARY: EmpiricalTrustBoundary |
   None = None`. Across the whole tree the only assignment is that declaration and one
   `monkeypatch.setattr` in a test. `operational_boundary()` (line 703) raises
   `genuine_authority_not_provisioned` while it is `None`;
   `provision_genuine_authority()` and `register_genuine_authority()` are deliberate
   failing symbols. `load_operational_authority()` returns a **verified
   `OperationalAuthority` object** and `load_boundary_with_producer_key()` returns a
   **boundary object** — nothing connects those objects to the module global that every
   operational entry point consults. This is intentional (it is the F03 anti-self-grant
   property, and a test forbids the runbook from telling the owner to patch the global),
   but it means an owner following the runbook verbatim reaches a boundary they cannot
   install.

3. **Four of the five authority files/keys are owner-local and cannot exist here.**
   The anchor store and commitment are protected files on the owner's NTFS volume; the
   loader **refuses off Windows by construction**
   (`operational_authority_requires_native_host`). The producer HMAC key already exists in
   the original bundle's custody. The execution, issuance and review private keys do not
   exist and must be generated in their own custodians' environments.

Finding 2 is the one genuine engineering gap. It is **narrow and bounded** — see §9.

---

## 1. Status vocabulary

Every prerequisite below carries exactly one of:

| status | meaning |
|---|---|
| **IMPLEMENTED** | the production code exists at the cited location and does what is claimed |
| **CONTRACT_VERIFIED** | IMPLEMENTED **and** exercised by the test suite on this Linux host |
| **OWNER_LOCAL_VERIFICATION_REQUIRED** | IMPLEMENTED in code, but can only be demonstrated on the owner's Windows host |
| **OPERATIONAL_PROVISIONING_REQUIRED** | the code is ready; the *material* (key, policy, registry, identity) does not exist and must be established by an authorized party |
| **BLOCKED** | something prevents the step even with all material present |
| **NOT_AUTHORIZED** | the step is outside this checkpoint's authority |

**Contract-verified is not provisioned.** No row marked `CONTRACT_VERIFIED` or
`IMPLEMENTED` constitutes operational authority. Nothing here is provisioned.

---

## 2. Prerequisite matrix

### A. Producer capture and provenance

| # | prerequisite | implementation | status |
|---|---|---|---|
| A1 | Authenticated capture of the bundle (marker + six sibling digests) | `empirical_candidate.authenticate_capture` ; `a2_seam_worker.derive_identity_from_bytes` | CONTRACT_VERIFIED |
| A2 | Producer HMAC verification of the manifest/marker | `a2_seam_evidence` producer-HMAC path; key supplied via `provision_boundary(producer_hmac_key=...)` | CONTRACT_VERIFIED |
| A3 | Six-sibling digest set re-derived and compared | `empirical_candidate.authenticate_capture`, `empirical_issuance.require_sibling_set` (`issuance_sibling_set_wrong`) | CONTRACT_VERIFIED |
| A4 | The producer HMAC key itself | owner-local; inside the existing bundle custody. **Must not be regenerated** (`TERM1_A2_EMPIRICAL_IMPLEMENTATION_20261202.md` §8 Phase 1) | OPERATIONAL_PROVISIONING_REQUIRED |

*Missing material:* A4 only. *Authorized to establish:* the owner, from existing custody.
*Stop condition:* if the producer key does not verify the existing bundle manifest, stop —
the bundle is not the one this route was built for.

### B. Original artifact identity

| # | prerequisite | implementation | status |
|---|---|---|---|
| B1 | The authorized identity is a hard-wired constant, not a caller argument | `empirical_candidate.ORIGINAL_ARTIFACT` (line 86) | IMPLEMENTED |
| B2 | An operational boundary is forced onto that identity | `provision_boundary(..., test_only=False)` → `target = dict(ORIGINAL_ARTIFACT)` (line 684) | IMPLEMENTED |
| B3 | A test-only boundary can never target it | `provision_boundary` refuses `test_boundary_on_original` (line 680) | CONTRACT_VERIFIED |
| B4 | Panel contract digest and feature order both checked | `verify_original_artifact` → `verify_target_artifact`; `ORIGINAL_FEATURE_ORDER = ("age","sex","cp","trestbps","restecg")` | CONTRACT_VERIFIED |
| B5 | The owner's actual bundle matches B1 byte for byte | owner-local check of manifest/source/panel digests | OWNER_LOCAL_VERIFICATION_REQUIRED |

`ORIGINAL_ARTIFACT` as recorded: bundle
`cai_real_cleveland_d047_20261027T070610Z_deffa577`, manifest
`089f931b…e5d4a`, source `a74b7efa…27c8`, panel contract `c18ad4cd…7b8`, model
`cai_real_da-a2_da_a2_resting_v1` `0.2.0`, profile `CLEVELAND_D047_FROZEN_V1`.

*Stop condition for B5:* any digest mismatch means the bundle presented is not the
authorized artifact. Do not proceed by relaxing the constant — that is the anti-substitution
property.

### C. Execution-authorization key

| # | prerequisite | implementation | status |
|---|---|---|---|
| C1 | Policy/grant signature verification scheme | `empirical_candidate.verify_execution_authorization`; `POLICY_ATTESTATION_SCHEME = "ed25519-local-empirical-policy-v1"` | CONTRACT_VERIFIED |
| C2 | Signature checking against the boundary's execution public key | `empirical_candidate._verify_*` with `boundary.execution_authorization_public` | CONTRACT_VERIFIED |
| C3 | The execution **private** key | does not exist; must be generated offline in owner custody | OPERATIONAL_PROVISIONING_REQUIRED |
| C4 | Its public half present in the anchor store | `OPERATIONAL_PUBLIC_KEYS` entry `execution_authorization_public` | OPERATIONAL_PROVISIONING_REQUIRED |

*Authorized to establish:* the owner, offline. *Ordering:* after the store/commitment
files exist (§D), before any grant is signed (§F).

### D. Independent trust anchor and review identity

| # | prerequisite | implementation | status |
|---|---|---|---|
| D1 | Anchor store schema and strict loader | `empirical_authority.load_anchor_store`, `ANCHOR_STORE_SCHEMA`, `STORE_FIELDS` | CONTRACT_VERIFIED |
| D2 | Separate commitment file, canonical digest over the store | `load_anchor_commitment`, `canonical_store`, `commitment_digest` | CONTRACT_VERIFIED |
| D3 | Store digest must equal the commitment's | `load_operational_authority` step 4, `compare_digest` → `operational_anchor_commitment_mismatch` | CONTRACT_VERIFIED |
| D4 | Field agreement (deployment/owner/reviewer/target) | `load_operational_authority` step 5 → `operational_anchor_target_mismatch` | CONTRACT_VERIFIED |
| D5 | Owner ≠ reviewer | step 6 → `operational_roles_not_separated` | CONTRACT_VERIFIED |
| D6 | The three role keys are distinct material | `role_digests()` + set-length check | CONTRACT_VERIFIED |
| D7 | Native access-policy check (custodian-only ACLs) | `verify_protected_storage` → `operational_storage_access_policy_unverified` | OWNER_LOCAL_VERIFICATION_REQUIRED |
| D8 | Refuses off Windows | `operational_authority_requires_native_host` | CONTRACT_VERIFIED |
| D9 | The two protected files themselves | do not exist | OPERATIONAL_PROVISIONING_REQUIRED |
| D10 | A **named independent reviewer** with their own custody | no real identity exists and none may be invented | OPERATIONAL_PROVISIONING_REQUIRED |
| D11 | The review private key, generated by the reviewer, never by the owner | reviewer's act | OPERATIONAL_PROVISIONING_REQUIRED |
| D12 | An independent written review procedure | must be prepared by the reviewer | OPERATIONAL_PROVISIONING_REQUIRED |

*Critical ordering:* D10/D11 must be established **by the reviewer on a different
machine**, before the commitment is written (D3), because the commitment records the
reviewer's identity and the store carries the reviewer's public key.

*Stop condition:* if reviewer and owner are the same natural person, stop. The separation
is cryptographic and structural, not documentary.

### E. Operational authority boundary and deployment binding

| # | prerequisite | implementation | status |
|---|---|---|---|
| E1 | Boundary constructed only from verified material | `load_boundary_with_producer_key` — only the producer key comes from the caller | IMPLEMENTED |
| E2 | An operational boundary without a commitment is refused at construction | `provision_boundary` → `operational_boundary_without_commitment` (line 673) | CONTRACT_VERIFIED |
| E3 | The commitment digest is carried in the boundary | `anchor_commitment_sha256` field | IMPLEMENTED |
| E4 | The production gate `_require_operational_boundary()` | `empirical_runner.py:1634` — reads `OPERATIONAL_BOUNDARY`, refuses if absent or `test_only` | IMPLEMENTED |
| E5 | **A production path that installs a verified boundary into that gate** | `empirical_authority.install_operational_boundary` — sealed private ledger, no global, no object parameter (**OPR-01/F01, see the correction packet**) | **CORRECTED** |
| E6 | Deployment/commit/tree binding | `_commit_of` / `_tree_of` read from the verified store | IMPLEMENTED |
| E7 | Genuine root registration from verified material | `a2_seam_evidence.register_verified_operational_root` — re-derives the digest, refuses non-`OperationalAuthority` | CONTRACT_VERIFIED |

### F. Policy, registry and grant documents

| # | prerequisite | implementation | status |
|---|---|---|---|
| F1 | Policy schema and strict validation | `POLICY_KEYS`, `validate_policy` (key set, shapes, interval ≤ 24 h, reference coupling) | CONTRACT_VERIFIED |
| F2 | Policy must be **signed** | `POLICY_ATTESTATION_KEYS`, `ed25519-local-empirical-policy-v1` | CONTRACT_VERIFIED |
| F3 | A ratified policy document | `RATIFIED_POLICY == {}`; `ratify_empirical_policy` refuses by design | OPERATIONAL_PROVISIONING_REQUIRED |
| F4 | Registry entry schema and review-role signature | `verify_registry_entry` → `empirical_registry_untrusted` | CONTRACT_VERIFIED |
| F5 | A signed eligibility registry entry for **this** artifact | does not exist | OPERATIONAL_PROVISIONING_REQUIRED |
| F6 | Reference disposition decided (`NOT_AVAILABLE` vs `AUTHENTICATED_MATCH`) | schema supports both; `reference_evidence_sha256` null-or-64-hex | OPERATIONAL_PROVISIONING_REQUIRED |
| F7 | The signed execution grant | `sign_execution_authorization` + `verify_execution_authorization` | OPERATIONAL_PROVISIONING_REQUIRED (the signing act) |

*Authorized to establish:* F3 by Central/owner ratification; F4–F5 signed by the
**reviewer**; F6 by the owner (do not fabricate a reference to satisfy a schema); F7 by the
execution-authorization custodian.

### G. Runtime qualification

| # | prerequisite | implementation | status |
|---|---|---|---|
| G1 | Required pins declared | `empirical_candidate.expected_runtime()` / `REQUIRED_PINS` | CONTRACT_VERIFIED |
| G2 | Measured pins compared, refusal on mismatch | `empirical_runtime_not_pinned`; record `qualification = "PINS_MATCH"` only on an exact match (`empirical_runner.py:1385`) | CONTRACT_VERIFIED |
| G3 | The qualified standalone runtime | `E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe` — measured and accepted at V13-R5 | OWNER_LOCAL_VERIFICATION_REQUIRED |
| G4 | The pins above | Python 3.12.9 / NumPy 1.26.4 / SciPy 1.15.3 / scikit-learn 1.6.1 / Joblib 1.4.2 / Threadpoolctl 3.6.0 | OWNER_LOCAL_VERIFICATION_REQUIRED |

*Stop condition:* `PINNED_HOST_DOWNGRADE_NOT_EXERCISABLE` is not a failure of this route;
an actually off-pin host is. Review requires `qualification == "PINS_MATCH"`
(`review_completed_run`, line 1618), so an off-pin run cannot be reviewed as genuine.

### H. Restricted worker identity

| # | prerequisite | implementation | status |
|---|---|---|---|
| H1 | Distinct custodian and worker tokens, validated | `windows_protected_staging.evaluate_custodian_and_worker_tokens` | CONTRACT_VERIFIED |
| H2 | Worker must not be admin/system/elevated | `identity_separation` clauses in the session report | CONTRACT_VERIFIED |
| H3 | Machine-wide interpreter reachable by the worker | `_resolve_worker_python_executable` → `worker_python_inaccessible_per_user_install` | OWNER_LOCAL_VERIFICATION_REQUIRED |
| H4 | The restricted account | `.\cai-a1-stage-worker` — exists, must not be recreated or have its password reset | OWNER_LOCAL_VERIFICATION_REQUIRED |

### I. Reservation and terminal-completion lifecycle

| # | prerequisite | implementation | status |
|---|---|---|---|
| I1 | Durable reserve before any staging | `LocalConsumptionState.reserve`; `empirical_runner.py` step C | CONTRACT_VERIFIED |
| I2 | ONE completion point enclosing every later step | `CompletionSite` constructed immediately after the reservation (`empirical_runner.py:917`); `finish` in the `finally` | CONTRACT_VERIFIED |
| I3 | Mandatory evidence phases gate COMMITTED | `MANDATORY_EVIDENCE_PHASES`, `evidence_validated` in `finish` | CONTRACT_VERIFIED |
| I4 | Named burn reasons | `execution_failed` / `mandatory_evidence_invalid:<phases>` / `incomplete_sequence:<phase>` — the operational path passes `reason=""` (`empirical_runner.py:925`) and gets these, not a fixed label | CONTRACT_VERIFIED |
| I5 | Replay refused, high-water enforced | `empirical_authorization_already_consumed`, `empirical_high_water_regressed` | CONTRACT_VERIFIED |
| I6 | Interrupted-transition reconciliation | `reconcile_terminal_state` — applies only a decision the ledger already holds | CONTRACT_VERIFIED |
| I7 | Revocation re-read before issuance | `assert_not_revoked` (`issuance.REFUSAL_REVOCATION_STATE`) | CONTRACT_VERIFIED |
| I8 | The protected state directory and revocation list | `<boundary.state_dir>/consumption`; must be prepared by the owner | OPERATIONAL_PROVISIONING_REQUIRED |

Stated limitations, carried unchanged: `NOT_PROOF_AGAINST_FULL_SYSTEM_RESTORE`,
`REMOTE_REVOCATION_UNKNOWN_UNTIL_MATERIALIZED_LOCALLY`,
`NOT_PROOF_AGAINST_CUSTODIAN_ACCOUNT_COMPROMISE`, `ANTI_SUBSTITUTION_NOT_ANTI_COMPROMISE`.

### J. Independent review

| # | prerequisite | implementation | status |
|---|---|---|---|
| J1 | Review signing over the **completed record digest** | `review_completed_run` → `sign_review` | CONTRACT_VERIFIED |
| J2 | Refuses technical-only records | `NOT_ISSUABLE_TECHNICAL_ONLY` when `qualification != "PINS_MATCH"` | CONTRACT_VERIFIED |
| J3 | Refuses a non-native custody record | `NOT_ISSUABLE_NATIVE_OBSERVATIONS_ABSENT` | CONTRACT_VERIFIED |
| J4 | Review must not precede the results it attests | signed **after** execution, over the record digest; nothing signed earlier contains anything signed later | IMPLEMENTED |
| J5 | An actual independent reviewer, their key, their sign-off | does not exist | OPERATIONAL_PROVISIONING_REQUIRED |

### K. Genuine evidence issuance and verification

| # | prerequisite | implementation | status |
|---|---|---|---|
| K1 | Issuance key identity bound to the boundary's issuance public key | `_verify_issuance_key_identity` → `issuance_key_identity_mismatch`; derives the Ed25519 public from the supplied seed and compares | CONTRACT_VERIFIED |
| K2 | Genuine envelope signed in the accepted format, nothing appended outside the MAC | `empirical_issuance.sign_envelope`; supplemental is a **separate** MAC'd document naming the envelope digest | CONTRACT_VERIFIED |
| K3 | Expectations from independent material, never from the envelope | `build_final_record` / `genuine_supplemental_facts` take the boundary, ticket, ledger and review | CONTRACT_VERIFIED |
| K4 | Verified by the same function an independent operator uses | `verify_issued_genuine_evidence` (`empirical_runner.py:2049`) | CONTRACT_VERIFIED |
| K5 | Genuine root must be registered from **verified** material | `is_registered_genuine_root` consults `_VERIFIED_ROOTS` only, never the patchable `_GENUINE_ROOTS` | CONTRACT_VERIFIED |
| K6 | Fabricated evidence cannot be used as genuine | `issuance_domain_is_fabricated` (control N10) | CONTRACT_VERIFIED |
| K7 | The issuance private key | does not exist; **issuance custody, not the owner's login session** | OPERATIONAL_PROVISIONING_REQUIRED |
| K8 | The issuance role's public half in the anchor store | `evidence_issuance_public` | OPERATIONAL_PROVISIONING_REQUIRED |

### L. Downstream A3 and B dependencies

| # | prerequisite | status |
|---|---|---|
| L1 | An issued genuine A2 envelope (K) | NOT_AUTHORIZED |
| L2 | A3's own activation decision | NOT_AUTHORIZED |
| L3 | B's own activation decision | NOT_AUTHORIZED |
| L4 | C3 | NOT_AUTHORIZED |
| L5 | Merge | HOLD |

Nothing in A3, B or C3 is reachable before K completes. This audit establishes no
dependency of theirs that is not already recorded elsewhere.

### M. Integration handoff prerequisites

| # | prerequisite | status |
|---|---|---|
| M1 | A2 evidence accepted by Central | NOT_AUTHORIZED (follows K) |
| M2 | Documented evidence-format handoff to A3 | NOT_AUTHORIZED |
| M3 | Preserved five-feature order and panel contract for downstream consumers | IMPLEMENTED (`ORIGINAL_FEATURE_ORDER`, `DA_PANEL_CONTRACT_SHA256`) |

---

## 3. Status roll-up

Counted mechanically from the matrix rows above (75 rows), so the table is auditable
against it.

| status | count | items |
|---|---|---|
| IMPLEMENTED | 8 | B1, B2, E1, E3, E4, E6, J4, M3 |
| CONTRACT_VERIFIED | 39 | A1–A3, B3–B4, C1–C2, D1–D6, D8, E2, E7, F1–F2, F4, G1–G2, H1–H2, I1–I7, J1–J3, K1–K6 |
| OWNER_LOCAL_VERIFICATION_REQUIRED | 6 | B5, D7, G3, G4, H3, H4 |
| OPERATIONAL_PROVISIONING_REQUIRED | 15 | A4, C3–C4, D9–D12, F3, F5–F7, I8, J5, K7–K8 |
| BLOCKED | 1 | **E5** — no production installer for the verified boundary |
| NOT_AUTHORIZED | 6 | L1–L5, M1–M2 |

**The single BLOCKED item is the only engineering gap.** Everything else is either proven
or is material that does not exist yet and must be established by an authorized party.

---

## 4. Dependency ordering

```
D9,D10,D11,D12  (reviewer identity + their key + procedure — by the REVIEWER)
      |
      v
C3,C4  K7,K8  (execution + issuance keys, offline, distinct custody)
      |
      v
D1,D2,D3,D4,D5,D6,D7  (write store + commitment; verify on Windows)
      |
      v
E5  (install the verified boundary — CURRENTLY BLOCKED)
      |
      v
F3  (ratified policy)  ->  F6 (reference disposition)  ->  F4,F5 (signed registry entry)
      |
      v
F7  (signed execution grant)  ->  verify before reserving
      |
      v
I1..I8  (reserve -> execute -> cleanup)  [one attempt, ONE]
      |
      v
J5  (independent review over the completed record digest)
      |
      v
K1..K6  (issue + verify the genuine envelope)
      |
      v
L1  ->  A3 / B / C3 (all still HOLD)
```

Notes that matter:

* The reviewer's material must precede the commitment, because the commitment records the
  reviewer identity and the store carries their public key.
* The execution and issuance keys must be **distinct** (`role_digests()`), so they cannot
  be generated in one sitting with one seed.
* The policy must precede the grant (the grant carries the policy digest), and the registry
  entry must precede the grant (the grant carries the review-role signature).
* E5 must precede F7's *use*, because `_require_operational_boundary()` is what the
  issuance path consults — but the grant can be *signed* offline beforehand.

---

## 5. Verification evidence required per gate

| gate | the artifact that proves it |
|---|---|
| reviewer identity | the reviewer's public key and a signed statement of independence, held by the reviewer |
| store + commitment | both file SHA256s, plus `load_operational_authority` returning an authority whose `anchor_commitment_sha256` equals `commitment_digest(store)` |
| boundary installed | `empirical_candidate.genuine_authorities_absent()` returning `{"operational_boundary": False}` |
| policy | the signed policy document and its `policy_digest_of` value |
| registry | the signed entry and `verify_registry_entry` passing against the boundary |
| grant | `verify_execution_authorization` passing **before** the reservation |
| execution | the session report's `identity_separation`, `stage_protection`, `worker_execution`, `resource_and_cleanup` clauses and the `NATIVE_HANDLE_PINNED` custody |
| completion | the durable ledger entry: `COMMITTED`, `executor_ran: true`, `evidence_validated: true`, `consistent: true` |
| review | the review record and the reviewer's signature over the record digest |
| issuance | `verify_issued_genuine_evidence` passing, and `is_registered_genuine_root(root) == True` |

---

## 6. Failure and stop conditions (route-wide)

Stop the whole attempt and leave the authorization **spent** if any of these occurs — this
is the runbook's own list, kept intact:

* any signature, anchor or binding check fails at any stage;
* the runtime is off-pin, or custody is not native;
* `cleanup_verified` is not `True`;
* more than one deserialization is observed;
* any refusal code appears where a PASS was expected;
* reviewer and owner are the same identity;
* two role keys share material;
* the bundle presented is not `ORIGINAL_ARTIFACT`;
* the store does not hash to the commitment.

Recovery: a failed attempt **burns** its reservation. Issue a **new** authorization with a
**higher** high-water sequence. Never re-use, re-sign or "restore" a spent authorization.
`NOT_PROOF_AGAINST_FULL_SYSTEM_RESTORE` is a known limitation, not a permitted recovery.

---

## 7. What is deliberately NOT in this tree, and why

| absent | why it is the correct design |
|---|---|
| any operational private key | key material must never live in the reviewed source tree |
| any way for code to grant itself operational authority | F03 removed caller-created trust; the loader refuses off Windows and refuses a caller-supplied commitment |
| a test-only path to the original artifact | refused at construction (`test_boundary_on_original`) |
| a bare-digest trust registration | `register_genuine_root` refuses a string; only verified material registers |
| a CLI that provisions operational keys | provisioning is an offline owner act, not a program |
| `RATIFIED_POLICY` contents | ratification is an owner/Central act outside the repository |

---

## 8. Honest statement of what "ready" means here

The mechanism is ready. The keys, the identities, the policy, the registry entry, the
reference disposition and the reviewer's sign-off are **not**, and none of them can be
manufactured by engineering. Calling this route "ready to run" would be false; calling it
"ready to provision" is accurate.

---

## 9. The one genuine blocker, and a bounded correction proposal

### E5 — no production path installs a verified operational boundary

**Exact source evidence.**

`term1_ai_worker/empirical_candidate.py:700`

```python
OPERATIONAL_BOUNDARY: EmpiricalTrustBoundary | None = None
```

`term1_ai_worker/empirical_candidate.py:703`

```python
def operational_boundary() -> EmpiricalTrustBoundary:
    boundary = OPERATIONAL_BOUNDARY
    if boundary is None:
        raise EmpiricalCandidateRefusal(REFUSAL_GENUINE_AUTHORITY_ABSENT, "absent")
    if boundary.test_only:
        raise EmpiricalCandidateRefusal(REFUSAL_GENUINE_AUTHORITY_ABSENT, "test_only")
    return boundary
```

`term1_ai_worker/empirical_runner.py:1634` `_require_operational_boundary()` calls
`candidate.operational_boundary()`, so genuine issuance depends on that global.

`term1_ai_worker/empirical_authority.py:514` `load_boundary_with_producer_key()` returns a
fully verified boundary **object** — and there is no function that stores it.

`grep -rn "OPERATIONAL_BOUNDARY" --include=*.py .` returns, outside tests and docstrings,
only the declaration (700), the read (705) and the report (730). There is no setter.

**Consequence.** An owner who performs every provisioning step correctly obtains a
verified `OperationalAuthority` and a verified boundary in memory, and
`_require_operational_boundary()` still refuses. The only ways forward today are (a) a
source edit or a module-global assignment — which the runbook explicitly forbids and a
test forbids the runbook from recommending — or (b) a new bounded correction.

**Assessment.** This is a real gap in the *plumbing between two correct components*, not a
weakness in either. The loader is strict and the gate is strict; they are simply not
joined.

**~~Proposed~~ REJECTED correction, and what replaced it.**

The sketch below was this audit's proposal. **Central rejected it, and Central was
right**: `isinstance(authority, OperationalAuthority)` is not proof of a verified
origin — the dataclass is public and any test can build one — and step 5 assigns a
module global, which is a value a caller writes into the place the question is asked.
It is retained here only so the record shows what was proposed and why it failed.

```python
def install_operational_boundary(authority, *, producer_hmac_key, state_dir):
    """REJECTED SKETCH — do not implement."""
    # 1. isinstance(authority, OperationalAuthority)  -- NOT proof of anything
    ...
    # 5. empirical_candidate.OPERATIONAL_BOUNDARY = boundary   -- a caller write
```

**What replaced it (OPR-01/F01, implemented).** The installer takes a **root path**, not
an object, so a hand-built authority has nowhere to go; it re-derives the commitment
from the files on disk at install time; and the installed boundary lives in a private
ledger sealed to the live loader functions, which `candidate.operational_boundary()`
reads. `OPERATIONAL_BOUNDARY` no longer exists. A monkeypatched loader, a replaced
ledger entry or an assigned old global is detected at the next read.
See `TERM1_A2_OPR01_OPERATIONAL_READINESS_CORRECTION_20261202.md` §1.

**Scope.** One new function, its acceptance tests, a runbook step, no change to any
existing behaviour, no change to the fabricated campaign.

**Authorization.** This audit is not authorized to implement it. Recorded here for Central
review, per the instruction to document a real operational blocker with exact source
evidence and propose a narrowly bounded correction.

---

## 10. Governance

```
OPERATIONAL_READINESS_AUDIT=COMPLETE
BLOCKERS_FOUND=1  (E5, plumbing only; bounded correction proposed, NOT implemented)
OPERATIONAL_AUTHORITY_PROVISIONING=NOT_AUTHORIZED
ORIGINAL_ARTIFACT_ACCESS=NOT_AUTHORIZED
ORIGINAL_ARTIFACT_EXECUTION=NOT_AUTHORIZED
GENUINE_EVIDENCE_ISSUANCE=NOT_AUTHORIZED
HISTORICAL_ADMISSION=CLOSED
A3=HOLD  B=HOLD  C3=HOLD  MERGE=HOLD
```

No key was generated. No private material was accessed. No operational entry point was
executed. No source file was modified.
