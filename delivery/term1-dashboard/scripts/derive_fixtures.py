"""Derive every extra demonstration payload from the pinned IBEE engine.

Why this exists
---------------
The dashboard must show states the four shipped IBEE fixtures do not cover:
LIME **withheld**, the scientific path **abstained** because an optional panel
field is legitimately missing, an **OCR-confirmed** provenance, and the patient
status-only projection for each assessment lifecycle state. Hand-writing those
payloads would be a competing explanation engine (forbidden), so this script
mutates only the *fabricated input* and records exactly what the pinned engine
``render_explanation()`` returns.

The pinned engine lives in a throwaway checkout of revision
``6ca8f60e15049e4ee7b8e7069814940ec0eac166`` (IBEE-R1) -- never in this
workspace::

    git archive 6ca8f60e15049e4ee7b8e7069814940ec0eac166 term1_explanations \
        | tar -x -C /tmp/ibee_r1
    python3 scripts/derive_fixtures.py --ibee /tmp/ibee_r1 --out term1_dashboard/data

The fabricated evidence descriptor is passed **explicitly**
(``provenance=fabricated_fixture_provenance()``). Since R1 the engine refuses a
doctor projection whose evidence is not the issued ``FABRICATED_FIXTURE``
descriptor, and it withholds the scientific section for anything unverified, so
omitting the argument is a real compatibility break rather than a default.

Outputs
-------
``data/derived/doctor_<scenario>_<lang>.json``   six doctor payloads
``data/derived/patient_lifecycle_<lang>.json``   ten patient payloads per language

Each derived doctor payload is the engine's exact output. Each patient lifecycle
file is ``{"schema": ..., "cases": {case_id: payload}}`` where every payload is
likewise the engine's exact output for a mutated but still contract-valid input.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from pathlib import Path

IBEE_REVISION = "6ca8f60e15049e4ee7b8e7069814940ec0eac166"

LANGUAGES = ("en", "ar-EG")
LANG_SUFFIX = {"en": "en", "ar-EG": "ar_eg"}

DOCTOR_SCENARIOS = {
    # scenario id -> (mutation function name, per-language)
    "standard": None,  # the pinned fixture itself; nothing is written
    "withheld": "withheld_lime",
    "abstained": "optional_field_absent",
    "ocr": "ocr_provenance",
}

PATIENT_CASES: dict[str, dict] = {
    "draft": {"status": "DRAFT", "reason_code": None, "result": False, "review": ("NOT_REVIEWED", 0)},
    "input_validated": {
        "status": "INPUT_VALIDATED",
        "reason_code": None,
        "result": False,
        "review": ("NOT_REVIEWED", 0),
    },
    "inference_running": {
        "status": "INFERENCE_RUNNING",
        "reason_code": None,
        "result": False,
        "review": ("NOT_REVIEWED", 0),
    },
    "pending_review": {
        "status": "PENDING_REVIEW",
        "reason_code": None,
        "result": True,
        "review": ("NOT_REVIEWED", 0),
    },
    "reviewed_accepted": {
        "status": "PENDING_REVIEW",
        "reason_code": None,
        "result": True,
        "review": ("ACCEPTED", 1),
    },
    "reviewed_rejected": {
        "status": "PENDING_REVIEW",
        "reason_code": None,
        "result": True,
        "review": ("REJECTED", 1),
    },
    "reassessment_requested": {
        "status": "PENDING_REVIEW",
        "reason_code": None,
        "result": True,
        "review": ("REASSESSMENT_REQUESTED", 1),
    },
    "inference_unavailable": {
        "status": "INFERENCE_UNAVAILABLE",
        "reason_code": "real_ai_not_authorized",
        "result": False,
        "review": ("NOT_REVIEWED", 0),
    },
    "abstained": {
        "status": "INFERENCE_ABSTAINED",
        "reason_code": "optional_panel_field_missing",
        "result": False,
        "review": ("NOT_REVIEWED", 0),
    },
    "inference_error": {
        "status": "INFERENCE_ERROR",
        "reason_code": "worker_error",
        "result": False,
        "review": ("NOT_REVIEWED", 0),
    },
}


def _base(input_path: Path) -> dict:
    return json.loads(input_path.read_text(encoding="utf-8"))


def _withheld(data: dict) -> dict:
    out = copy.deepcopy(data)
    out["result"]["lime_status"] = "WITHHELD_QUALITY_NOT_MET"
    out["result"]["lime"] = None
    out["result"]["lime_meta"]["quality_status"] = "LOCAL_APPROXIMATION_QUALITY_NOT_MET"
    return out


def _optional_field_absent(data: dict) -> dict:
    out = copy.deepcopy(data)
    out["result"] = None
    out["assessment"]["status"] = "INFERENCE_ABSTAINED"
    out["assessment"]["reason_code"] = "optional_panel_field_missing"
    out["assessment"].pop("current_result_id", None)
    out["snapshot"]["inputs"]["trestbps"] = None
    out["snapshot"]["units"].pop("trestbps", None)
    out["snapshot"]["provenance"].pop("trestbps", None)
    out["snapshot"]["missing_reasons"] = {"trestbps": "not_measured"}
    return out


def _ocr_provenance(data: dict) -> dict:
    out = copy.deepcopy(data)
    out["snapshot"]["source_kind"] = "synthetic_demo_ocr_confirmed"
    out["snapshot"]["provenance"] = {
        feature: "ocr_confirmed" for feature in out["snapshot"]["provenance"]
    }
    return out


MUTATIONS = {
    "withheld_lime": _withheld,
    "optional_field_absent": _optional_field_absent,
    "ocr_provenance": _ocr_provenance,
}


def _patient_case_input(data: dict, case: dict) -> dict:
    out = copy.deepcopy(data)
    if case["result"]:
        out["assessment"]["status"] = case["status"]
        out["assessment"]["reason_code"] = case["reason_code"]
    else:
        out["result"] = None
        out["assessment"].pop("current_result_id", None)
        out["assessment"]["status"] = case["status"]
        out["assessment"]["reason_code"] = case["reason_code"]
    review_state, review_version = case["review"]
    out["assessment"]["review_state"] = review_state
    out["assessment"]["review_version"] = review_version
    return out


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="derive dashboard demonstration payloads")
    parser.add_argument("--ibee", required=True, type=Path, help="checkout root containing term1_explanations/")
    parser.add_argument("--out", required=True, type=Path, help="dashboard package data/ root")
    args = parser.parse_args(argv)

    sys.path.insert(0, str(args.ibee))
    from term1_explanations import (  # noqa: PLC0415 - late import by design
        fabricated_fixture_provenance,
        render_explanation,
    )
    from term1_explanations.testing import (  # noqa: PLC0415 - late import by design
        build_fabricated_doctor_presentation,
    )

    fabricated = fabricated_fixture_provenance()

    input_path = args.ibee / "term1_explanations" / "fixtures" / "presentation_input.json"
    base = _base(input_path)
    derived_dir = args.out / "derived"
    derived_dir.mkdir(parents=True, exist_ok=True)
    manifest: list[dict] = []

    for scenario, mutation in DOCTOR_SCENARIOS.items():
        if mutation is None:
            continue
        for language in LANGUAGES:
            rendered = build_fabricated_doctor_presentation(
                MUTATIONS[mutation](base),
                language=language,
                provenance=fabricated,
            )
            text = json.dumps(rendered, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
            name = f"doctor_{scenario}_{LANG_SUFFIX[language]}.json"
            (derived_dir / name).write_text(text, encoding="utf-8")
            manifest.append(
                {
                    "file": f"derived/{name}",
                    "role": "doctor",
                    "scenario": scenario,
                    "language": language,
                    "sha256": _sha256(text),
                    "bytes": len(text.encode("utf-8")),
                    "presentation_status": rendered["presentation_status"],
                }
            )

    for language in LANGUAGES:
        cases = {}
        for case_id, case in PATIENT_CASES.items():
            cases[case_id] = render_explanation(
                _patient_case_input(base, case),
                role="patient",
                language=language,
                provenance=fabricated,
            )
        document = {
            "schema": "cardioassist.term1.dashboard.patient_lifecycle_set/v1",
            "source_revision": IBEE_REVISION,
            "generator": "scripts/derive_fixtures.py (pinned term1_explanations.render_explanation)",
            "note": (
                "Every payload is the pinned engine's exact patient projection for a "
                "fabricated input in the named lifecycle state. Patient projections are "
                "always PATIENT_DISPLAY_UNAUTHORIZED / STATUS_ONLY."
            ),
            "language": language,
            "cases": cases,
        }
        text = json.dumps(document, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
        name = f"patient_lifecycle_{LANG_SUFFIX[language]}.json"
        (derived_dir / name).write_text(text, encoding="utf-8")
        manifest.append(
            {
                "file": f"derived/{name}",
                "role": "patient",
                "scenario": "lifecycle",
                "language": language,
                "sha256": _sha256(text),
                "bytes": len(text.encode("utf-8")),
                "presentation_status": "PATIENT_DISPLAY_UNAUTHORIZED",
                "cases": sorted(cases),
            }
        )

    manifest_text = json.dumps(
        {
            "source_revision": IBEE_REVISION,
            "generator": "scripts/derive_fixtures.py",
            "provenance_argument": "term1_explanations.fabricated_fixture_provenance()",
            "doctor_renderer": "term1_explanations.testing.build_fabricated_doctor_presentation",
            "patient_renderer": "term1_explanations.render_explanation(role=\"patient\")",
            "engine_call": "doctor: term1_explanations.testing.build_fabricated_doctor_presentation(input, language=..., provenance=fabricated_fixture_provenance()); patient: term1_explanations.render_explanation(input, role=\"patient\", language=..., provenance=fabricated_fixture_provenance())",
            "files": sorted(manifest, key=lambda item: item["file"]),
        },
        indent=2,
        ensure_ascii=False,
    ) + "\n"
    (derived_dir / "MANIFEST.json").write_text(manifest_text, encoding="utf-8")
    for item in manifest:
        print(f"{item['file']:<42} {item['sha256']} {item['bytes']:>7} bytes  {item['presentation_status']}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
