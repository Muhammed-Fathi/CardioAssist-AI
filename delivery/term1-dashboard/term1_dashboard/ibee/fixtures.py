"""Pinned IBEE fixtures: loading, byte-identity verification, accessors.

Nothing here imports Streamlit, so the whole module is usable from tests and
from the handoff tooling.

Design rules encoded here
-------------------------
* Every file in ``data/ibee`` is byte-identical to the pinned IBEE revision.
  :func:`verify_pins` re-hashes the files on every call (cached) and
  :func:`load`` refuses to return a payload whose digest does not match
  ``SOURCES.json``.
* The patient projection is only ever returned through
  :func:`patient_payload`, which is documented and tested to be
  ``PATIENT_DISPLAY_UNAUTHORIZED`` / ``STATUS_ONLY``.
* The doctor projection is only ever returned through
  :func:`doctor_payload`, and only for a scenario id that exists on disk.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Final

DATA_DIR: Final[Path] = Path(__file__).resolve().parent.parent / "data"
IBEE_DIR: Final[Path] = DATA_DIR / "ibee"
DERIVED_DIR: Final[Path] = DATA_DIR / "derived"
DOCUMENT_DIR: Final[Path] = DATA_DIR / "demo_documents"

IBEE_REVISION: Final[str] = "6ca8f60e15049e4ee7b8e7069814940ec0eac166"
IBEE_TREE: Final[str] = "ca6f33bf52a1b504e1ad1bd93ac48ca58b4ae62c"
#: R1 is a commit on top of the branch snapshot UI01-UI04 was pinned to.
IBEE_BRANCH: Final[str] = "arena/7f525839-cardioassist-ai"
IBEE_SUPERSEDED_REVISION: Final[str] = "694f42b1ab7ea02b44ecae9a29e90fba7b641c85"

#: Evidence classes the pinned presentations can declare (IBEE-R1 ``provenance``).
EVIDENCE_CLASSES: Final[tuple[str, ...]] = (
    "FABRICATED_FIXTURE",
    "GENUINE_EDUCATIONAL_INFERENCE",
    "UNVERIFIED_UPSTREAM_PROVENANCE",
)
EVIDENCE_BASIS: Final[dict[str, str]] = {
    "FABRICATED_FIXTURE": "repository_pinned_fabricated_presentation_fixture",
    "GENUINE_EDUCATIONAL_INFERENCE": "trusted_D3_execution_receipt_and_persisted_result_boundary",
    "UNVERIFIED_UPSTREAM_PROVENANCE": "no_trusted_upstream_provenance_supplied",
}
#: Catalog keys the pinned message set defines per evidence class.
EVIDENCE_MESSAGE_KEYS: Final[dict[str, str]] = {
    "FABRICATED_FIXTURE": "evidence_fabricated",
    "GENUINE_EDUCATIONAL_INFERENCE": "evidence_genuine",
    "UNVERIFIED_UPSTREAM_PROVENANCE": "evidence_unverified",
}
#: Every lifecycle state the IBEE-R1 ``status.assessment_status`` enum defines.
ASSESSMENT_STATUSES: Final[tuple[str, ...]] = (
    "DRAFT",
    "INPUT_VALIDATED",
    "INFERENCE_RUNNING",
    "INFERENCE_SUCCEEDED",
    "PENDING_REVIEW",
    "INFERENCE_ABSTAINED",
    "INFERENCE_UNAVAILABLE",
    "INFERENCE_ERROR",
)

LANGUAGES: Final[tuple[str, ...]] = ("en", "ar-EG")
LANG_SUFFIX: Final[dict[str, str]] = {"en": "en", "ar-EG": "ar_eg"}

PATIENT_STATE: Final[str] = "PATIENT_DISPLAY_UNAUTHORIZED"
PATIENT_DISPLAY: Final[str] = "STATUS_ONLY"

DOCTOR_SCENARIOS: Final[dict[str, dict[str, str]]] = {
    "standard": {
        "label_en": "Doctor fixture — LIME certified",
        "label_ar": "نسخة الطبيب — LIME معتمد",
        "origin": "pinned fixture doctor_<lang>.json",
    },
    "withheld": {
        "label_en": "Doctor fixture — LIME withheld (quality not met)",
        "label_ar": "نسخة الطبيب — LIME محجوب (الجودة مش مستوفاة)",
        "origin": "derived/doctor_withheld_<lang>.json (pinned engine output)",
    },
    "abstained": {
        "label_en": "Doctor fixture — scientific path abstained (optional field missing)",
        "label_ar": "نسخة الطبيب — المسار العلمي امتنع (خانة اختيارية ناقصة)",
        "origin": "derived/doctor_abstained_<lang>.json (pinned engine output)",
    },
    "ocr": {
        "label_en": "Doctor fixture — OCR-confirmed provenance (not clinician verified)",
        "label_ar": "نسخة الطبيب — مصدر مؤكد بعد OCR (مش متحقق من طبيب)",
        "origin": "derived/doctor_ocr_<lang>.json (pinned engine output)",
    },
}

PATIENT_CASE_ORDER: Final[tuple[str, ...]] = (
    "draft",
    "input_validated",
    "inference_running",
    "pending_review",
    "inference_unavailable",
    "abstained",
    "inference_error",
    "reviewed_accepted",
    "reviewed_rejected",
    "reassessment_requested",
)


class PinError(RuntimeError):
    """Raised when a pinned file is missing, unreadable or not byte-identical."""


@dataclass(frozen=True)
class PinCheck:
    local_path: str
    source_path: str
    expected_sha256: str
    actual_sha256: str
    ok: bool
    bytes: int


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@lru_cache(maxsize=1)
def sources() -> dict[str, Any]:
    return json.loads((IBEE_DIR / "SOURCES.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def verify_pins() -> tuple[PinCheck, ...]:
    """Re-hash every pinned and derived payload against ``SOURCES.json``."""
    document = sources()
    checks: list[PinCheck] = []
    entries = [(IBEE_DIR, entry) for entry in document["files"]]
    entries += [(DERIVED_DIR, entry) for entry in document["derived"]["files"]]
    for base, entry in entries:
        local = entry["local_path"]
        path = base / local
        expected = entry["sha256"]
        if not path.exists():
            checks.append(
                PinCheck(local_path=local, source_path=entry.get("source_path", "derived"), expected_sha256=expected, actual_sha256="", ok=False, bytes=0)
            )
            continue
        actual = _sha256(path)
        checks.append(
            PinCheck(
                local_path=local,
                source_path=entry.get("source_path", "data/derived"),
                expected_sha256=expected,
                actual_sha256=actual,
                ok=actual == expected,
                bytes=path.stat().st_size,
            )
        )
    return tuple(checks)


def pins_ok() -> bool:
    return all(check.ok for check in verify_pins())


@lru_cache(maxsize=64)
def _read_json(path: str) -> dict[str, Any]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):  # pragma: no cover - defensive
        raise TypeError(f"{path} does not contain a JSON object")
    return payload


def _load_pinned(path: Path, expected: str, label: str) -> dict[str, Any]:
    actual = _sha256(path)
    if actual != expected:
        raise PinError(f"{label}: sha256 {actual} != pinned {expected}")
    return _read_json(str(path))


def _expected_sha(filename: str) -> tuple[str, str]:
    """Return (sha256, source_path) for a pinned or derived file name.

    ``filename`` may be a bare name (``patient_en.json``) or a path relative to
    ``data/ibee`` (``proposed_patient_b/patient_b_proposed_en.json``); the
    manifest always records the path form.
    """
    document = sources()
    for entry in document["files"]:
        if entry["local_path"] == filename or entry["local_path"].endswith("/" + filename):
            return entry["sha256"], entry["source_path"]
    for entry in document["derived"]["files"]:
        if entry["local_path"] == filename:
            return entry["sha256"], "data/derived (pinned engine output)"
    raise KeyError(f"{filename} is not recorded in SOURCES.json")


# --------------------------------------------------------------------------- IBEE
def presentation_input() -> dict[str, Any]:
    sha, _ = _expected_sha("presentation_input.json")
    return _load_pinned(IBEE_DIR / "presentation_input.json", sha, "presentation_input.json")


def presentation_schema() -> dict[str, Any]:
    sha, _ = _expected_sha("presentation.schema.json")
    return _load_pinned(IBEE_DIR / "presentation.schema.json", sha, "presentation.schema.json")


def knowledge_base() -> dict[str, Any]:
    sha, _ = _expected_sha("knowledge_base.json")
    return _load_pinned(IBEE_DIR / "knowledge_base.json", sha, "knowledge_base.json")


def ibee_messages() -> dict[str, Any]:
    sha, _ = _expected_sha("message_catalog.json")
    return _load_pinned(IBEE_DIR / "message_catalog.json", sha, "message_catalog.json")


def patient_payload(language: str) -> dict[str, Any]:
    """The pinned patient projection for ``language`` (always STATUS_ONLY)."""
    if language not in LANGUAGES:
        raise ValueError(f"unsupported language: {language}")
    filename = f"patient_{LANG_SUFFIX[language]}.json"
    sha, _ = _expected_sha(filename)
    payload = _load_pinned(IBEE_DIR / filename, sha, filename)
    if payload.get("presentation_status") != PATIENT_STATE:  # pragma: no cover - pin guard
        raise PinError(f"{filename} is not PATIENT_DISPLAY_UNAUTHORIZED")
    return payload


def doctor_payload(scenario: str, language: str) -> dict[str, Any]:
    """The pinned doctor projection, from the shipped fixture or a derived payload."""
    if language not in LANGUAGES:
        raise ValueError(f"unsupported language: {language}")
    if scenario not in DOCTOR_SCENARIOS:
        raise KeyError(f"unknown doctor scenario: {scenario}")
    suffix = LANG_SUFFIX[language]
    if scenario == "standard":
        filename = f"doctor_{suffix}.json"
        sha, _ = _expected_sha(filename)
        return _load_pinned(IBEE_DIR / filename, sha, filename)
    filename = f"doctor_{scenario}_{suffix}.json"
    sha, _ = _expected_sha(filename)
    return _load_pinned(DERIVED_DIR / filename, sha, filename)


def report_scenario(scenario: str, language: str) -> dict[str, Any]:
    """Assistant-facing text for one doctor scenario.

    Only ``source`` and ``assessment`` are taken, because those are the two
    blocks the pinned payloads genuinely disagree on (manual vs OCR provenance,
    and the review state). Every scientific number stays on the pinned doctor
    payload, so a scenario can never become a way to invent science.
    """
    payload = doctor_payload(scenario, language)
    return {
        "scenario": scenario,
        "label": DOCTOR_SCENARIOS[scenario]["label_en" if language == "en" else "label_ar"],
        "origin": DOCTOR_SCENARIOS[scenario]["origin"],
        "source": payload["source"],
        "assessment": payload["assessment"],
    }


def patient_lifecycle(language: str) -> dict[str, Any]:
    """All ten patient lifecycle payloads for ``language``, keyed by case id."""
    if language not in LANGUAGES:
        raise ValueError(f"unsupported language: {language}")
    filename = f"patient_lifecycle_{LANG_SUFFIX[language]}.json"
    sha, _ = _expected_sha(filename)
    document = _load_pinned(DERIVED_DIR / filename, sha, filename)
    cases = document["cases"]
    # Fail closed if a derived case ever stops being status-only.
    for case_id, payload in cases.items():
        if payload.get("presentation_status") != PATIENT_STATE:
            raise PinError(f"{filename}:{case_id} is not {PATIENT_STATE}")
    return cases


def derived_manifest() -> dict[str, Any]:
    return _read_json(str(DERIVED_DIR / "MANIFEST.json"))


def demo_documents() -> dict[str, Any]:
    return _read_json(str(DOCUMENT_DIR / "demo_reports.json"))


def feature_meaning_status(feature: dict[str, Any]) -> dict[str, str]:
    """The feature's declared meaning status and source (IBEE-R1 ``measurement``).

    R1 states, per feature, how much of the recorded *meaning* is established by
    the source and which document establishes it. The dashboard displays that
    verbatim; it never upgrades ``UNRESOLVED`` to a claim.
    """
    measurement = feature.get("measurement") or {}
    status = measurement.get("meaning_status") or measurement.get("category_meaning_status")
    return {
        "status": status or "",
        "source": measurement.get("meaning_source") or "",
    }


def ibee_feature(feature_id: str) -> dict[str, Any]:
    for feature in knowledge_base()["features"]:
        if feature["id"] == feature_id:
            return feature
    raise KeyError(f"feature {feature_id} is not in the pinned knowledge base")


def ibee_message(key: str, language: str) -> str:
    catalog = ibee_messages()["messages"][key]
    if language not in catalog:
        raise KeyError(f"IBEE message {key} has no {language} text")
    return catalog[language]


# ------------------------------------------------- proposed Patient B (design only)
#: The proposed Patient B contract and its two fabricated design examples are
#: pinned for design review *only*. Nothing below is reachable from the patient
#: renderer, from ``patient_payload`` or from any route the app builds: the
#: designed screen lives behind the separate reviewer area and an explicit gate
#: (``term1_dashboard.views.patient_b_study``).
PATIENT_B_ACTIVATION: Final[str] = "PATIENT_DISPLAY_B_NOT_AUTHORIZED"
PATIENT_B_FIXTURE_STATUS: Final[str] = "SYNTHETIC_DESIGN_TEST_ARTIFACT"
DESIGN_LOADER: Final[str] = "term1_dashboard.ibee.fixtures.patient_b_design_example"


def patient_b_schema() -> dict[str, Any]:
    """The proposed Patient B JSON Schema, byte-identical to the pinned copy."""
    sha, _ = _expected_sha("patient_b_proposed.schema.json")
    return _load_pinned(IBEE_DIR / "patient_b_proposed.schema.json", sha, "patient_b_proposed.schema.json")


def patient_b_design_example(language: str) -> dict[str, Any]:
    """One fabricated Patient B design example.

    Deliberately a *design* accessor: it is not named ``patient_payload``, it is
    never imported by a patient view, and it refuses to return anything whose
    activation or fixture status disagrees with the pinned design-only values.
    """
    if language not in LANGUAGES:
        raise ValueError(f"unsupported language: {language}")
    filename = f"patient_b_proposed_{LANG_SUFFIX[language]}.json"
    sha, _ = _expected_sha(filename)
    payload = _load_pinned(IBEE_DIR / "proposed_patient_b" / filename, sha, filename)
    if payload.get("activation_status") != PATIENT_B_ACTIVATION:
        raise PinError(f"{filename} does not carry {PATIENT_B_ACTIVATION}")
    if payload.get("fixture_status") != PATIENT_B_FIXTURE_STATUS:
        raise PinError(f"{filename} is not a {PATIENT_B_FIXTURE_STATUS}")
    if (payload.get("provenance") or {}).get("evidence_class") != "FABRICATED_FIXTURE":
        raise PinError(f"{filename} is not a fabricated design artifact")
    return payload


def audit_summary() -> dict[str, Any]:
    """Small dict the reviewer evidence screen renders."""
    checks = verify_pins()
    return {
        "revision": IBEE_REVISION,
        "tree": IBEE_TREE,
        "branch": IBEE_BRANCH,
        "superseded_revision": IBEE_SUPERSEDED_REVISION,
        "files": len(sources()["files"]),
        "design_only": sum(
            1
            for entry in sources()["files"]
            if entry["local_path"].startswith("proposed_patient_b/")
            or entry["local_path"] == "patient_b_proposed.schema.json"
        ),
        "derived": len(sources()["derived"]["files"]),
        "checked": len(checks),
        "ok": all(check.ok for check in checks),
        "checks": checks,
    }
