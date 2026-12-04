# OPR-01-R5/F04 — Native role-custody qualification (synthetic, test-only)

**Status:** `OWNER_NATIVE_QUALIFICATION=PREPARED_NOT_RUN`. Nothing in this document has
been executed. It is a procedure plus its exact prerequisites.

This qualification answers one question and only one: **on real Windows, under real
account identities and real ACLs, does the approved role model behave as the accepted
policy says it does?** It does not read the original artifact, does not execute the model,
does not generate genuine authority, does not consume an authorization, does not issue
evidence, and does not modify existing protected owner evidence.

---

## 1. Why it cannot be done in Arena

`empirical_authority.verify_protected_storage` refuses off Windows
(`acl_unverifiable`) before it evaluates anything. R5's mechanical matrix
(`tests/experiments/test_term1_a2_opr01r5_access_matrix.py`) therefore decides the
*policy* on synthetic descriptors, and this document supplies the *native* half. The two
are deliberately separate artifacts, and neither is presented as the other.

What R5 already established mechanically, and what remains for the owner host:

| finding | established by | native confirmation needed |
|---|---|---|
| the store policy admits custodian + SYSTEM + Administrators only | R5 matrix, real evaluator | yes — real DACL |
| a second principal with read is `unauthorized_stage_principal` | R5 matrix | yes |
| a role key judged by the custodian is `untrusted_stage_owner` | R5 matrix | yes |
| the same key judged by its own identity is accepted | R5 matrix | yes |
| the worker with any mutation mask is `worker_holds_forbidden_stage_mask` | R5 matrix | yes |
| the evaluator cannot distinguish mutable from immutable | R5 matrix | **no** — a property of the code |

---

## 2. Required accounts — exact requirements, for approval

Three role identities are required, and they are **not** provisionable from Arena. Central
must approve their creation (or confirm they already exist) before step 4 can run.

| role | requirement | why |
|---|---|---|
| `custodian` | a **dedicated standard local account**, no admin rights, owns the authority directory | the store's trusted-owner set is derived from the store's own owner; using an Administrator account collapses two roles into one |
| `reviewer` | a **separate standard local account**, no admin rights, no membership in the custodian's group, owns its key file | the entire point of the qualification is that the reviewer is a different security principal |
| `issuer` | a **third standard local account**, or an explicit Central decision to reuse one | the issuance contract requires an independent key; R5 does not silently reuse the reviewer |
| `.cai-a1-stage-worker` | the existing restricted worker, unchanged | it must be shown to hold **no** access to either private key |

**Explicitly not permitted:** using the restricted model worker as the independent
reviewer. Central named this; the qualification would prove nothing, because the worker's
whole purpose is to be less privileged than every role.

Also required:

* the volume must be **local NTFS** with persistent ACLs and no reparse point anywhere on
  the path to the test directory (the store policy checks this);
* the test directory must be **outside** the repository and outside any existing protected
  owner directory, so nothing existing is modified;
* `secedit`/`icacls` must be available (both are in-box).

**If Central does not authorize account creation, this qualification is BLOCKED at step 2
and the honest answer is `NATIVE_ROLE_CUSTODY_CONTRACT=EXPLICIT_BLOCKER`.**

---

## 3. Procedure

```powershell
# ============================ 0. PREFLIGHT (read-only) ======================
# Run on the owner host, in an elevated shell ONLY for steps 1-2 (account/ACL setup).
$PY   = "E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe"
$SRC  = "<absolute path of the verified isolated checkout>"
$ROOT = "E:\CAI-A2-R5-Qualification"     # NEW, empty, outside the repo
$BOOT = 'import sys; sys.path.insert(0, sys.argv.pop(1)); from term1_ai_worker.operational_interface import main; raise SystemExit(main())'

if (Test-Path $ROOT) { throw "target exists; this procedure never reuses or overwrites" }
New-Item -ItemType Directory -Path $ROOT | Out-Null

# volume + ancestry: local NTFS, no reparse point
& $PY -I -B -c "import sys;sys.path.insert(0,sys.argv[1]);from term1_ai_worker import windows_stage_security as s;print(s.verify_ntfs_volume_and_ancestors(sys.argv[2]))" $SRC $ROOT
# Expect the volume serial. A ProtectedStagingError here is a real blocker.

# ============================ 1. ACCOUNTS (requires approval) ===============
# Standard (non-admin) local accounts. Passwords are entered at the console, never here.
net user cai-r5-custodian /add
net user cai-r5-reviewer  /add
net user cai-r5-issuer    /add
# Verify none is an administrator:
net localgroup Administrators          # must NOT list any cai-r5-* account

# ====================== 2. SYNTHETIC MATERIAL, one owner each ===============
# 32-byte TEST seeds. NOT operational, NOT genuine, never used for issuance.
$dirs = @{
  custodian = "$ROOT\custodian"; reviewer = "$ROOT\reviewer"; issuer = "$ROOT\issuer"
}
foreach ($k in $dirs.Keys) { New-Item -ItemType Directory -Path $dirs[$k] | Out-Null }

# the four synthetic seeds (producer, review, issuance, execution-authorization)
& $PY -I -B -c "import os,sys;[open(os.path.join(sys.argv[1],n),'wb').write(os.urandom(32)) for n in ('producer.key',)]" $dirs.custodian
& $PY -I -B -c "import os,sys;[open(os.path.join(sys.argv[1],n),'wb').write(os.urandom(32)) for n in ('review.key',)]"   $dirs.reviewer
& $PY -I -B -c "import os,sys;[open(os.path.join(sys.argv[1],n),'wb').write(os.urandom(32)) for n in ('issuance.key',)]" $dirs.issuer

# ============================ 3. ACLs, per object ===========================
# The exact shapes R5's matrix expects. `icacls` with /inheritance:r removes inherited
# ACEs, which is what makes the DACL PROTECTED -- the policy refuses an inherited DACL.

# 3a. custodian material: custodian + SYSTEM + Administrators read; nobody else
icacls "$dirs.custodian" /inheritance:r /grant:r "cai-r5-custodian:(OI)(CI)R"
icacls "$dirs.custodian" /grant:r "SYSTEM:(OI)(CI)F" "Administrators:(OI)(CI)F"
icacls "$dirs.custodian\producer.key" /inheritance:r /grant:r "cai-r5-custodian:R"

# 3b. reviewer key: reviewer ONLY (plus SYSTEM/Administrators, which the policy permits)
icacls "$dirs.reviewer" /inheritance:r /grant:r "cai-r5-reviewer:(OI)(CI)R"
icacls "$dirs.reviewer" /grant:r "SYSTEM:(OI)(CI)F" "Administrators:(OI)(CI)F"
icacls "$dirs.reviewer\review.key" /inheritance:r /grant:r "cai-r5-reviewer:R"

# 3c. issuance key: issuer ONLY
icacls "$dirs.issuer" /inheritance:r /grant:r "cai-r5-issuer:(OI)(CI)R"
icacls "$dirs.issuer" /grant:r "SYSTEM:(OI)(CI)F" "Administrators:(OI)(CI)F"
icacls "$dirs.issuer\issuance.key" /inheritance:r /grant:r "cai-r5-issuer:R"

# ================= 4. THE DECISIVE PROBE: real policy, real ACLs ============
# This is the whole qualification. It calls the ACCEPTED functions and records what they
# decide. It writes one JSON report into $ROOT and changes nothing else.
$PROBE = @'
import json, sys
sys.path.insert(0, sys.argv[1])
from pathlib import Path
from term1_ai_worker import empirical_authority as authority
from term1_ai_worker import operational_interface as interface

root = Path(sys.argv[2])
report = {"objects": {}, "substitutions": []}

def judge(label, path, *, custodian_sid, expect):
    try:
        authority.verify_protected_storage(path, custodian_sid=custodian_sid,
                                           is_directory=False)
        verdict, code = "ACCEPTED", ""
    except Exception as error:
        verdict, code = "REFUSED", str(getattr(error, "code", "") or type(error).__name__)
    report["objects"][label] = {"verdict": verdict, "code": code,
                                "expected": expect,
                                "matches": (verdict == expect)}

# the custodian SID and the role SIDs, resolved from the REAL accounts
import subprocess
def sid_of(account):
    raw = subprocess.run(["whoami", "/user", "/fo", "csv", "/nh"],
                         capture_output=True, text=True).stdout
    return raw  # placeholder: see note below

custodian_sid = subprocess.run(
    ["powershell", "-NoProfile", "-Command",
     f"(New-Object System.Security.Principal.NTAccount('cai-r5-custodian')).Translate([System.Security.Principal.SecurityIdentifier]).Value"],
    capture_output=True, text=True).stdout.strip()
reviewer_sid = subprocess.run(
    ["powershell", "-NoProfile", "-Command",
     f"(New-Object System.Security.Principal.NTAccount('cai-r5-reviewer')).Translate([System.Security.Principal.SecurityIdentifier]).Value"],
    capture_output=True, text=True).stdout.strip()
issuer_sid = subprocess.run(
    ["powershell", "-NoProfile", "-Command",
     f"(New-Object System.Security.Principal.NTAccount('cai-r5-issuer')).Translate([System.Security.Principal.SecurityIdentifier]).Value"],
    capture_output=True, text=True).stdout.strip()
report["identities"] = {"custodian": custodian_sid, "reviewer": reviewer_sid,
                        "issuer": issuer_sid, "distinct": len({custodian_sid, reviewer_sid, issuer_sid})}

# EXPECTED: every role-owned object is ACCEPTED under its own SID ...
judge("reviewer_key_under_reviewer", root / "reviewer" / "review.key",
      custodian_sid=reviewer_sid, expect="ACCEPTED")
judge("issuer_key_under_issuer", root / "issuer" / "issuance.key",
      custodian_sid=issuer_sid, expect="ACCEPTED")
judge("producer_key_under_custodian", root / "custodian" / "producer.key",
      custodian_sid=custodian_sid, expect="ACCEPTED")
# ... and REFUSED under the custodian, which is R5/F01's contradiction reproducing natively
judge("reviewer_key_under_custodian", root / "reviewer" / "review.key",
      custodian_sid=custodian_sid, expect="REFUSED")
judge("issuer_key_under_custodian", root / "issuer" / "issuance.key",
      custodian_sid=custodian_sid, expect="REFUSED")

print(json.dumps(report, indent=2, sort_keys=True))
'@
$PROBE | Set-Content "$ROOT\probe.py" -Encoding utf8
& $PY -I -B "$ROOT\probe.py" $SRC $ROOT | Tee-Object -FilePath "$ROOT\qualification.json"

# A report with any "matches": false is a FAILED qualification. Do not summarise it away.
```

**Note on the probe as written:** `sid_of` is a leftover placeholder and must be deleted
before the run — the three explicit `Translate(...)` calls below it are the real identity
resolution. This is called out rather than left for the operator to discover.

---

## 4. Cross-role refusal checks (after the probe)

```powershell
# Run each as the OTHER role and confirm the refusal is an access denial, not a policy code.
# 4a. the reviewer cannot read the producer key
runas /user:cai-r5-reviewer "cmd /c type $ROOT\custodian\producer.key"      # must fail
# 4b. the custodian cannot read the reviewer key
runas /user:cai-r5-custodian "cmd /c type $ROOT\reviewer\review.key"        # must fail
# 4c. neither can read the issuance key
runas /user:cai-r5-custodian "cmd /c type $ROOT\issuer\issuance.key"        # must fail
# 4d. the restricted worker can read NOTHING above
runas /user:.cai-a1-stage-worker "cmd /c type $ROOT\reviewer\review.key"    # must fail
```

---

## 5. What this qualification does NOT establish

* It does not provision operational authority. Every seed is random test bytes.
* It does not touch the ratified artifact, and it does not execute a model.
* It does not consume an authorization or issue evidence.
* It does not validate the **issuance contract** beyond key custody: `issue` still needs
  its own reconciliation, which R5 records in the material inventory (§F05) rather than
  claiming here.
* It does not modify any existing protected owner evidence: it writes only under a new,
  empty directory, and refuses to run if that directory already exists.

**Stop for Central review.**
