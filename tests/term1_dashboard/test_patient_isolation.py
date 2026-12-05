"""The patient role must never be able to render anything scientific.

This is the enforcement layer behind the prose in the packet. It is deliberately
paranoid: it inspects the *source* of the patient view package for imports that
could reach a doctor payload, it checks the role router, and it renders the
patient screens in a headless Streamlit harness and scans everything the patient
role produced for doctor-only identifiers.
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

LANGUAGES = ("en", "ar-EG")


def _package(dashboard_root: Path) -> Path:
    return dashboard_root / "term1_dashboard"


def _code_only(path: Path) -> str:
    """Source with every docstring removed, so prose may name what code may not."""
    tree = ast.parse(path.read_text("utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
                node.body = body[1:] or [ast.Pass()]
    return ast.unparse(tree)


def test_patient_view_never_imports_the_doctor_projection(dashboard_root: Path):
    """Static check: the patient module must not name the doctor payload."""
    source = _code_only(_package(dashboard_root) / "views" / "patient.py")
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            names = {alias.name for alias in node.names}
            assert "doctor_payload" not in names, "patient view imports doctor_payload"
            assert "doctor" != (node.module or "").split(".")[-1], "patient view imports the doctor view"
        if isinstance(node, ast.Name):
            assert node.id != "doctor_payload", "patient view references doctor_payload"
    assert "doctor_payload" not in source


def test_patient_b_study_reads_only_the_design_artifact(dashboard_root: Path):
    """Design study isolation: pinned Patient B example, no doctor payload, no result store."""
    source = _code_only(_package(dashboard_root) / "views" / "patient_b_study.py")
    assert "doctor_payload" not in source
    assert "patient_payload" not in source
    assert "patient_b.load" in source
    tree = ast.parse(source)
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            imported.add(node.module or "")
    # Relative imports are rendered by ``ast.unparse`` without their leading
    # dots, so compare on the final module segment.
    segments = {module.split(".")[-1] for module in imported if module}
    # ``import streamlit as st`` is an ast.Import, not an ast.ImportFrom.
    assert segments == {"__future__", "typing", "ibee", "ui"}, imported
    plain = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    assert plain == {"streamlit"}, plain


def test_patient_role_has_no_scientific_or_design_screen(monkeypatch):
    """The role router is the only navigation source, so check it directly."""
    import streamlit as st

    from term1_dashboard import state

    monkeypatch.setitem(st.session_state, "role", "patient")
    assert state.nav_options() == state.PATIENT_SCREENS
    assert "scientific" not in state.nav_options()
    assert "design" not in state.nav_options()
    assert "evidence" not in state.nav_options()

    monkeypatch.setitem(st.session_state, "role", "doctor")
    assert state.nav_options() == state.DOCTOR_SCREENS
    assert "documents" not in state.nav_options()

    for reviewer_role in ("design", "evidence"):
        monkeypatch.setitem(st.session_state, "role", reviewer_role)
        assert state.nav_options() == ()


def test_set_screen_refuses_a_screen_outside_the_role(monkeypatch):
    import streamlit as st

    from term1_dashboard import state

    monkeypatch.setitem(st.session_state, "role", "patient")
    with pytest.raises(ValueError):
        state.set_screen("scientific")
    monkeypatch.setitem(st.session_state, "role", "doctor")
    with pytest.raises(ValueError):
        state.set_screen("documents")


def test_nav_labels_are_distinct_per_role(catalog_module, monkeypatch):
    """Two screens with the same label would silently collapse in a radio widget."""
    import streamlit as st

    from term1_dashboard import state

    for role in ("patient", "doctor"):
        monkeypatch.setitem(st.session_state, "role", role)
        for language in LANGUAGES:
            monkeypatch.setitem(st.session_state, "language", language)
            labels = state.nav_labels()
            assert len(set(labels)) == len(labels), f"{role}/{language}: {labels}"


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("screen", ["auth", "overview", "new_assessment", "assessments", "documents", "review", "messages", "history"])
def test_patient_screens_render_without_scientific_leakage(contract_module, language: str, screen: str):
    """Render the real patient screen and scan every element it produced."""
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(Path(__file__).resolve().parents[2] / "delivery" / "term1-dashboard" / "app.py"), default_timeout=120)
    app.session_state["role"] = "patient"
    app.session_state["language"] = language
    app.session_state["patient_screen"] = screen
    app.run()
    assert not app.exception, [str(item.value) for item in app.exception]

    rendered = []
    for kind in ("markdown", "caption", "subheader", "text", "title", "header"):
        for element in getattr(app, kind, []):
            rendered.append(str(element.value))
    blob = "\n".join(rendered)
    assert contract_module.find_doctor_only_tokens(blob) == (), f"{screen}/{language} leaked a doctor-only token"
    # The score, the attributions and the LIME weights must not appear at all.
    for forbidden in ("0.6547", "0.2381", "0.5833", "CERTIFIED", "calibrated research score"):
        assert forbidden not in blob, f"{screen}/{language} rendered {forbidden!r}"


@pytest.mark.parametrize("language", LANGUAGES)
def test_patient_screens_never_claim_pending_review_is_accepted(language: str):
    """The only permitted mentions of acceptance are explicit negations."""
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(Path(__file__).resolve().parents[2] / "delivery" / "term1-dashboard" / "app.py"), default_timeout=120)
    app.session_state["role"] = "patient"
    app.session_state["language"] = language
    app.session_state["patient_screen"] = "review"
    app.session_state["lifecycle_case"] = "pending_review"
    app.run()
    assert not app.exception
    blob = "\n".join(str(element.value) for element in getattr(app, "markdown", []))
    blob += "\n".join(str(element.value) for element in getattr(app, "caption", []))

    # every mention of acceptance in either language must be a negation
    negations_en = ("not an accepted", "not accepted", "does not mean", "is not a diagnosis")
    negations_ar = ("مش تقييم مقبول", "مش معناه", "مش تشخيص", "ماينفعش")
    for sentence in blob.replace("\n", " ").split(". "):
        lowered = sentence.lower()
        if "accepted" in lowered:
            assert any(neg in lowered for neg in negations_en), sentence
        if "مقبول" in sentence or "اتقبل" in sentence:
            assert any(neg in sentence for neg in negations_ar), sentence

    # and the status must be described as pending, not as settled
    assert "PENDING_REVIEW" in blob or "مستني" in blob
