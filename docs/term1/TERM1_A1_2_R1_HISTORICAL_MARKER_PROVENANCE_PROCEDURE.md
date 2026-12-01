# Term 1 A1.2-R1 — Historical acceptance marker provenance: owner-local procedure boundary

- **Date:** 2026-12-01 (UTC) · **Branch:** `arena/86a17d3f-cardioassist-ai`
- **Status:** `PROCEDURE_BOUNDARY_ONLY` — authorizes nothing; opens nothing; no historical artifact access is authorized in this checkpoint.
- **Scope:** the D-047-family `POST_RUN_ACCEPTANCE.json` marker's *historical* provenance — how an owner-local reviewer would establish (or fail to establish) it. This document does not access, copy, hash, or deserialize any historical bundle.

## 0. Current state (unchanged by this document)

`POST_RUN_ACCEPTANCE.json` provenance remains **`UNRESOLVED (SYNTHETIC_FIXTURE_ONLY_HISTORICAL_UNRESOLVED)`**.
Hashing the bytes observed today **does not authenticate their historical origin**: a digest proves byte identity with whatever was hashed, never *who* created the bytes, *when*, under *which* grant, or via *which* custody chain. Any test or report that treats a marker digest as provenance authentication is incorrect and must be corrected if found.

## 1. The five distinct questions (never collapse them)

### (a) Original historical provenance evidence — *if independently available*
Evidence created contemporaneously with the alleged acceptance event: the original signed acceptance record, its custody log, the contemporaneous run manifest, or an independently archived copy verified against an independently established pin. This is the only question that can establish *historical* provenance, and it can be answered only from material that exists **outside this repository and outside any single operator's present-day machine**. If no such material exists, historical provenance stays UNRESOLVED; that is a finding, not a defect to be repaired by hashing.

### (b) Present-day authenticated artifact inspection
What this checkout can do today (and all it can do): pin and authenticate the *present-day* bytes of any bundle an owner explicitly places under review — manifest HMAC under the locally held producer key, captured-byte verification, quarantine checks — and record exactly what was observed. Present-day authentication establishes only: "these bytes, seen now, are byte-identical to the bytes hashed now, and are authentic under the local producer key held now." It cannot establish when the key was generated, by whom, or whether the marker was minted at the alleged time.

### (c) Original producer HMAC verification
Verifying the manifest's `local_producer_attestation` (and the marker's own integrity, if any) with the producer key authenticates possession of the key by whoever signed, and integrity of the signed payload — **not** the date, the signer's identity, the authorization, or the historical event. If the historical producer key is unavailable, ungenerated, or of unknown custody, even this step is absent; a passing HMAC proves key possession, nothing more.

### (d) Current marker consistency + quarantine checks
Byte-stable checks available today: marker binds `bundle_dir_name`, `expected_source_sha256`, version literal, `accepted_for_loading is True`; no quarantine sentinel anywhere in the inventory; capture is byte-stable source↔stage; sizes/digests match the manifest; bounded duplicate-free JSON. These checks detect corruption and substitution *now*; none is evidence about the past. A marker passing all checks remains UNRESOLVED for historical purposes.

### (e) Independent review + contemporary admission decision
If (a) is unavailable, the owner may **separately and explicitly** decide to admit the artifact *on present-day evidence alone* under a documented, contemporaneous admission procedure: (b)+(c)+(d) executed fresh, executed and witnessed by the named owner, recorded as "present-day admitted under procedure X on date Y," with the admission's limits stated (synthetic-eligibility rules still apply; no historical claim made). **This alternative changes the proposed admission policy.** It requires **separate owner ratification**; it must be recorded as a policy change; it must **never retroactively assert historical provenance**; it does not update, relabel, or relieve the UNRESOLVED historical status of the marker; it cannot be used to unblock A2 execution, which remains `NOT_RUN` and unauthorized.

## 2. What no checkpoint before a dedicated owner decision may do

No hashing-as-provenance; no marker rewrite, normalization, re-signing, or "repair"; no inferring dates from file-system mtimes; no cross-machine byte comparison against an unpinned network copy; no treatment of the synthetic fixture marker as the historical one; no use of a (b)-style verification as input to any admission decision without (e)'s explicit ratification; no claim in any document, test, or report that historical provenance is established.

## 3. Evidence layout for a future owner-local review (when authorized)

If and when the owner authorizes an owner-local review, it produces exactly these sanitized aggregates, and nothing else enters the repository:
- (a) availability verdict: `PROVENANCE_EVIDENCE_PRESENT | PROVENANCE_EVIDENCE_ABSENT | NOT_ASSESSED` with the independent pin/digest actually verified;
- (b) present-day verification result: per-file SHA-256 set, manifest HMAC verdict, quarantine scan verdict — all aggregates, no payloads;
- (c) producer HMAC verdict: `AUTHENTICATED | NOT_AUTHENTICATED | KEY_UNAVAILABLE | NOT_ASSESSED`;
- (d) consistency verdicts: marker/binding/inventory/quarantine — exact refusal codes, no values;
- (e) if attempted: the contemporaneous admission record's own digest and decision ID, labelled as a **policy change**, with explicit "historical provenance: UNRESOLVED" carried forward.

## 4. Ratification status

UNRATIFIED. The A1.2-R1 correction publishes the boundary and the refusal semantics; it does not open (a)–(e) for execution. Any artifact access, any admission-policy change, or any A2 consequence requires its own owner decision, its own reviewed procedure, and Central Engineering acceptance. Historical marker status remains **UNRESOLVED**.
