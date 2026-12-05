"""UI04 evidence: the captured screenshots must match what the app can render.

The capture harness is the only thing that proves the dashboard was *looked at*,
so its report is treated as a deliverable with its own invariants.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

EXPECTED_SHOTS = 31


@pytest.fixture(scope="module")
def report(dashboard_root):
    path = dashboard_root / "screenshots" / "CAPTURE_REPORT.json"
    assert path.exists(), "run scripts/capture_screenshots.py before this test"
    return json.loads(path.read_text("utf-8"))


def test_report_records_a_clean_run(report):
    assert report["captured"] == EXPECTED_SHOTS
    assert report["failed"] == 0
    assert report["console_errors"] == []
    assert len(report["captures"]) == EXPECTED_SHOTS


def test_every_shot_has_a_png_on_disk(dashboard_root, report):
    for shot in report["captures"]:
        assert "error" not in shot, shot
        path = dashboard_root / shot["path"]
        assert path.exists(), shot["path"]
        assert path.stat().st_size > 8_000, f"{shot['path']} looks empty"
        # a screenshot of a blank page would have no text in it
        assert shot["chars"] > 800, shot["stem"]
        assert shot["captured_height_px"] >= 1000, shot["stem"]


def test_both_languages_and_both_directions_were_captured(report):
    languages = {shot["language_code"] for shot in report["captures"]}
    directions = {shot["direction"] for shot in report["captures"]}
    assert languages == {"en", "ar-EG"}, languages
    assert directions == {"ltr", "rtl"}, directions


def test_every_required_screen_was_captured(report):
    required = {
        ("patient", "overview"),
        ("patient", "new_assessment"),
        ("patient", "documents"),
        ("patient", "messages"),
        ("patient", "review"),
        ("doctor", "dashboard"),
        ("doctor", "assessment"),
        ("doctor", "scientific"),
        ("doctor", "review"),
        ("doctor", "notifications"),
        ("design", None),
    }
    captured = {(shot["role"], shot["screen"]) for shot in report["captures"]}
    assert required <= captured, required - captured


def test_named_states_are_covered(report):
    names = {shot["stem"] for shot in report["captures"]}
    for expected in (
        "20_doctor_scientific_withheld_en",
        "21_doctor_scientific_abstained_ar",
        "22_doctor_scientific_ocr_en",
        "27_design_gate_en",
        "28_design_study_ar",
        "30_reviewer_evidence_ar",
        "31_patient_b_study_en",
    ):
        assert expected in names, expected


def test_report_records_the_revision_it_was_taken_against(report, ibee_fixtures):
    assert report["ibee_revision"] == ibee_fixtures.IBEE_REVISION
    assert report["url"].startswith("http")
    assert report["viewport_rtl_checked"] is True


def test_report_is_sanitized(report):
    """No tokens, cookies or credentials in the evidence file."""
    blob = json.dumps({key: value for key, value in report.items() if key != "captures"}).lower()
    for forbidden in ("password", "cookie", "authorization", "bearer", "secret", "api_key"):
        assert forbidden not in blob, forbidden


def test_no_stale_screenshots(dashboard_root, report):
    """Every PNG in the folder belongs to this run, so nothing is hand-waved."""
    listed = {Path(shot["path"]).name for shot in report["captures"]}
    on_disk = {path.name for path in (dashboard_root / "screenshots").glob("*.png")}
    assert on_disk == listed, on_disk ^ listed


@pytest.mark.parametrize("stem", ["28_design_study_ar", "31_patient_b_study_en"])
def test_design_study_capture_actually_opened_the_study(report, stem: str):
    """Shots 28/31 must show the proposed study, not the gate or browser chrome."""
    study = next(shot for shot in report["captures"] if shot["stem"] == stem)
    # the harness verifies this against the live page before it screenshots
    assert study["design_study_open"] is True
    assert study["chars"] > 2000


def test_the_design_captures_are_the_pinned_patient_b_study(report, ibee_fixtures):
    """UI-R1 replaced the independent example: the captures must show the proposal."""
    for stem in ("28_design_study_ar", "31_patient_b_study_en"):
        shot = next(item for item in report["captures"] if item["stem"] == stem)
        assert "Proposed Patient B" in shot["text_excerpt"] or "المريض B" in shot["text_excerpt"], stem
        value = float(ibee_fixtures.patient_b_design_example("en")["research_score"]["value"])
        assert f"{value:.4f}" in shot["text_excerpt"], stem
        assert "PATIENT_DISPLAY_B_NOT_AUTHORIZED" in shot["text_excerpt"], stem


def test_no_capture_is_covered_by_streamlit_chrome(report):
    for shot in report["captures"]:
        assert "Deploy this app using" not in shot["text_excerpt"], shot["stem"]
        assert "Streamlit Community Cloud" not in shot["text_excerpt"], shot["stem"]
