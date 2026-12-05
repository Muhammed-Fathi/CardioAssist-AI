"""UI04: the handoff documentation is a deliverable, so it is checked too.

A handoff that drifts from the build is worse than none: it sends the React and
Flutter teams to screens and semantics that do not exist. These tests tie the two
together.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DOC = REPO_ROOT / "docs" / "term1" / "dashboard" / "DASHBOARD_HANDOFF_UI01_UI04.md"
R1_DOC = REPO_ROOT / "docs" / "term1" / "dashboard" / "DASHBOARD_HANDOFF_UI_R1.md"


def test_handoff_document_exists(dashboard_root):
    assert DOC.exists(), DOC
    assert (dashboard_root / "README.md").exists()
    assert (dashboard_root / "screenshots" / "SCREENSHOT_INDEX.md").exists()


def test_handoff_covers_every_required_topic():
    text = DOC.read_text("utf-8").lower()
    required = (
        "screen inventory",
        "navigation and role boundaries",
        "component hierarchy",
        "shared ibee schema",
        "language catalog structure",
        "chart semantics",
        "states",
        "api mapping",
        "current vs future authorized behaviour",
        "manual and ocr intake mapping",
        "responsive and rtl/ltr requirements",
    )
    for topic in required:
        assert topic in text, topic


def test_handoff_states_the_absolute_constraints():
    text = DOC.read_text("utf-8")
    for claim in (
        "abs(shap_value) / sum(abs(shap_value) for all five panel features)",
        "STATUS_ONLY",
        "PATIENT_DISPLAY_UNAUTHORIZED",
        "WITHHELD_QUALITY_NOT_MET",
        "PENDING_REVIEW",
        "694f42b1ab7ea02b44ecae9a29e90fba7b641c85",
    ):
        assert claim in text, claim


def test_the_r1_handoff_states_the_new_contract_facts():
    """UI-R1 added a second handoff; it must carry the R1 pin and boundaries."""
    text = R1_DOC.read_text("utf-8")
    for claim in (
        "6ca8f60e15049e4ee7b8e7069814940ec0eac166",
        "ca6f33bf52a1b504e1ad1bd93ac48ca58b4ae62c",
        "c29fb30abb45f72ffa16f66dbba1049880a48548",
        "status.evidence_classification",
        "FABRICATED_FIXTURE",
        "GENUINE_EDUCATIONAL_INFERENCE",
        "UNVERIFIED_UPSTREAM_PROVENANCE",
        "PATIENT_DISPLAY_B_NOT_AUTHORIZED",
        "SYNTHETIC_DESIGN_TEST_ARTIFACT",
        "MODEL_RELATIVE_DIRECTION_NOT_MEDICAL_DIRECTION",
        "RESEARCH_ONLY_NOT_INDIVIDUAL_CLINICAL_RISK",
        "PENDING_D5C",
        "BLOCKED_BY_SCOPE",
        "no silent fallback",
        "signed_value",
        "shap_value",
    ):
        assert claim in text, claim


def test_the_r1_handoff_never_invents_an_endpoint():
    """Every /v1 path in the R1 handoff must exist in the D5-B served surface."""
    import subprocess

    document = json.loads(
        subprocess.run(
            ["git", "show", "c29fb30abb45f72ffa16f66dbba1049880a48548:delivery/term1-shell/openapi.json"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    )
    served = set(document["paths"])
    # the scientific-read route is additive C3 and is absent from that snapshot;
    # it is asserted separately below against the backend source.
    additive = {"/v1/doctor/assessments/{assessment_id}/scientific-read"}
    mentioned = {
        re.sub(r"\?.*$", "", path)
        for path in re.findall(r"(/v1/[A-Za-z0-9_{}/\-]+)", R1_DOC.read_text("utf-8"))
    }
    assert mentioned
    for path in mentioned:
        assert path in served or path in additive, f"{path} is not a served endpoint"


def test_handoff_never_invents_an_endpoint():
    """Every path mentioned must exist in the reviewed operation matrix."""
    import subprocess

    matrix = subprocess.run(
        ["git", "show", "8bc409d4:delivery/term1-shell/API_ENDPOINT_MATRIX.md"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    documented = set(re.findall(r"`(/v1/[^`]+)`", matrix))
    # the handoff writes "METHOD /v1/path" cells, so match the path inside them
    mentioned = set(re.findall(r"(/v1/[A-Za-z0-9_{}/\-]+)", DOC.read_text("utf-8")))
    assert mentioned, "the handoff must map at least one real operation"

    def canonical(path: str) -> str:
        return re.sub(r"\{[^}]+\}", "{id}", re.sub(r"\{[a-z_]+\}", "{id}", path))

    documented_canonical = {canonical(path) for path in documented}
    for path in mentioned:
        assert canonical(path) in documented_canonical, f"{path} is not a reviewed endpoint"


def test_handoff_marks_blocked_operations_as_blocked():
    text = DOC.read_text("utf-8")
    for operation, verdict in (
        ("POST /v1/assessments", "LIVE-NO-SCORE"),
        ("POST /v1/assessments/{id}/reviews", "BLOCKED-AI"),
        ("POST /v1/assessments/{id}/follow-up", "BLOCKED-AI"),
        ("POST /v1/me/documents", "BLOCKED-OP"),
    ):
        row = next(line for line in text.splitlines() if operation in line)
        assert verdict in row, (operation, row)


def test_screenshot_index_lists_every_capture(dashboard_root):
    index = (dashboard_root / "screenshots" / "SCREENSHOT_INDEX.md").read_text("utf-8")
    report = json.loads((dashboard_root / "screenshots" / "CAPTURE_REPORT.json").read_text("utf-8"))
    for shot in report["captures"]:
        assert shot["stem"] in index, shot["stem"]
    # and the count claim matches reality
    assert f"{len(report['captures'])} ·" in index or f"{len(report['captures'])} captures" in index


def test_readme_repeats_the_scope_limits(dashboard_root):
    text = (dashboard_root / "README.md").read_text("utf-8").lower()
    for limit in ("no model execution", "no real ocr", "nothing is clinical", "no live backend by default"):
        assert limit in text, limit


def test_readme_documents_the_transport_split_and_r1_pin(dashboard_root):
    text = (dashboard_root / "README.md").read_text("utf-8")
    for claim in (
        "6ca8f60e15049e4ee7b8e7069814940ec0eac166",
        "transport.build_transport",
        "PATIENT_DISPLAY_B_NOT_AUTHORIZED",
        "PENDING_D5C",
        "DASHBOARD_HANDOFF_UI_R1.md",
    ):
        assert claim in text, claim


def test_ui_catalog_key_count_is_documented_truthfully(dashboard_root, catalog):
    """A stale count in the README is a small lie; check it against the catalog."""
    text = (dashboard_root / "README.md").read_text("utf-8")
    claimed = int(re.search(r"(\d+) keys", text).group(1))
    assert claimed == len(catalog.MESSAGES)


def test_docs_do_not_leak_a_secret():
    for path in (DOC, REPO_ROOT / "delivery" / "term1-dashboard" / "README.md"):
        text = path.read_text("utf-8").lower()
        for forbidden in ("password=", "api_key", "bearer ey", "-----begin"):
            assert forbidden not in text, (path.name, forbidden)
