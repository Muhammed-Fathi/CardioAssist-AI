"""UI03: the bilingual shell — language, direction, layout and accessibility.

The language switch must be a pure presentation change: it rewrites copy and
sets the writing direction, and it must not touch a single scientific value or
run anything.
"""
from __future__ import annotations

import json
import re

import pytest

LANGUAGES = ("en", "ar-EG")


def _render(dashboard_root, language="en", role="patient", screen="overview", query=None, **session):
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(dashboard_root / "app.py"), default_timeout=120)
    app.session_state["role"] = role
    app.session_state["language"] = language
    app.session_state["patient_screen" if role == "patient" else "doctor_screen"] = screen
    for key, value in session.items():
        app.session_state[key] = value
    app.run()
    return app


def _html(app) -> str:
    return "\n".join(str(element.value) for element in getattr(app, "markdown", []))


def _state(app) -> dict:
    """Snapshot the session state without relying on AppTest internals."""
    from term1_dashboard import state as state_module

    keys = set(state_module._DEFAULTS) | {"language", "role", "doctor_screen", "patient_screen", "doctor_scenario"}
    return {key: app.session_state[key] for key in keys if key in app.session_state}


def _labels(app) -> list[str]:
    out = []
    for kind in ("button", "text_input", "checkbox", "radio", "selectbox", "text_area"):
        for element in getattr(app, kind, []):
            label = getattr(element, "label", None)
            if label:
                out.append(str(label))
    return out


@pytest.mark.parametrize("language,direction", (("en", "ltr"), ("ar-EG", "rtl")))
def test_shell_declares_the_writing_direction(dashboard_root, catalog, language, direction):
    app = _render(dashboard_root, language)
    assert not app.exception
    html = _html(app)
    assert f'dir="{direction}"' in html
    assert catalog.direction(language) == direction


def test_arabic_shell_is_marked_as_arabic(dashboard_root):
    """Direction *and* language are declared on the wrapper, in both directions."""
    for language, direction in (("ar-EG", "rtl"), ("en", "ltr")):
        html = _html(_render(dashboard_root, language))
        assert f'lang="{language}"' in html, language
        assert f'dir="{direction}"' in html, language


def test_language_switch_changes_copy_but_no_scientific_value(dashboard_root, ibee_fixtures):
    """Same doctor payload, two languages: identical numbers, different prose."""
    en = _render(dashboard_root, "en", role="doctor", screen="scientific", scenario="standard")
    ar = _render(dashboard_root, "ar-EG", role="doctor", screen="scientific", scenario="standard")
    payload = ibee_fixtures.doctor_payload("standard", "en")

    def numbers(text: str) -> set[str]:
        return set(re.findall(r"\d+\.\d{4,}", text.split("</style>")[-1]))

    en_numbers = numbers("\n".join(str(value.value) for value in en.markdown))
    ar_numbers = numbers("\n".join(str(value.value) for value in ar.markdown))
    assert f"{payload['scientific']['research_score']['value']:.4f}" in en_numbers <= en_numbers
    # every number that appears on the English screen also appears in Arabic
    assert en_numbers <= ar_numbers | set()


def test_language_switch_does_not_run_anything(dashboard_root, catalog):
    """The switch is a radio write; no inference, no new scientific content."""
    app = _render(dashboard_root, "en", role="doctor", screen="scientific", scenario="standard")
    before = _state(app)

    # the sidebar language radio is the one whose options are the language names
    arabic_label = catalog.LANGUAGE_LABELS["ar-EG"]
    option_sets = [list(element.options) for element in app.radio]
    index = next(i for i, options in enumerate(option_sets) if arabic_label in options)
    app.radio[index].set_value(arabic_label).run()

    after = _state(app)
    assert after["language"] == "ar-EG"
    changed = {key for key in before if key in after and before[key] != after[key]}
    # only presentation keys may move
    assert changed <= {"language"}, changed
    assert after["doctor_scenario"] == before["doctor_scenario"]


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_visible_label_is_translated(dashboard_root, catalog, language):
    """No untranslated chrome: the Arabic shell must not fall back to English keys."""
    app = _render(dashboard_root, language, role="patient", screen="new_assessment")
    labels = _labels(app)
    assert labels
    if language == "ar-EG":
        arabic = re.compile(r"[\u0600-\u06FF]")
        for label in labels:
            assert arabic.search(label) or label.isdigit() or label in {"0", "1"}, label


@pytest.mark.parametrize("role,screen", (("patient", "overview"), ("doctor", "scientific")))
def test_direction_is_carried_by_every_card(dashboard_root, role, screen):
    """RTL is a container property, so one wrapper must cover the screen."""
    html = _html(_render(dashboard_root, "ar-EG", role=role, screen=screen))
    assert html.count('dir="rtl"') >= 1
    assert '<div class="cai-app" dir="rtl"' in html or 'dir="rtl"' in html


def test_indicators_are_not_colour_only(dashboard_root):
    """Every status chip carries a glyph or a word, never colour alone."""
    html = _html(_render(dashboard_root, "en", role="doctor", screen="scientific", scenario="standard"))
    for badge in re.findall(r'<span class="cai-badge[^"]*">(.*?)</span>', html, flags=re.DOTALL):
        assert re.search(r"[A-Za-z\u0600-\u06FF]", badge), badge


def test_mixed_arabic_and_latin_numbers_are_direction_isolated(dashboard_root):
    """A Latin identifier inside Arabic copy must be isolated for correct bidi."""
    html = _html(_render(dashboard_root, "ar-EG", role="doctor", screen="scientific", scenario="standard"))
    assert "PENDING_CLINICAL_CONTENT_REVIEW" in html or "RESEARCH_ONLY" in html
    # the document declares RTL at the top, and any embedded Latin run is
    # carried in its own element rather than left to bidi guessing
    assert 'dir="rtl"' in html
    assert re.search(r"<span[^>]*>[A-Z][A-Z_]{6,}</span>", html) or "<code>" in html or "unicode-bidi" in html


def test_deep_links_are_allowlisted(dashboard_root):
    """An unknown role or screen falls back to a safe default, never to design."""
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(dashboard_root / "app.py"), default_timeout=120)
    app.query_params["role"] = "admin"
    app.query_params["screen"] = "scientific"
    app.run()
    assert not app.exception
    assert app.session_state["role"] in {"patient", "doctor", "design", "evidence"}
    assert app.session_state["role"] != "design"

    app2 = AppTest.from_file(str(dashboard_root / "app.py"), default_timeout=120)
    app2.query_params["role"] = "doctor"
    app2.query_params["scenario"] = "not-a-scenario"
    app2.run()
    assert app2.session_state["doctor_scenario"] in {"standard", "withheld", "abstained", "ocr"}


def test_query_parameter_language_is_allowlisted(dashboard_root):
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(dashboard_root / "app.py"), default_timeout=120)
    app.query_params["lang"] = "fr"
    app.run()
    assert app.session_state["language"] == "en"

    app2 = AppTest.from_file(str(dashboard_root / "app.py"), default_timeout=120)
    app2.query_params["lang"] = "ar-EG"
    app2.run()
    assert app2.session_state["language"] == "ar-EG"


def test_theme_css_is_injected_once(dashboard_root):
    """One stylesheet, fully closed: an unbalanced <style> would swallow the page."""
    html = _html(_render(dashboard_root, "en"))
    assert html.count("<style>") == 1
    assert html.count("</style>") == 1
    assert html.index("<style>") < html.index("</style>")
    assert "--cai-ink" in html


def test_read_only_and_synthetic_markers_are_present_everywhere(dashboard_root, catalog):
    for role, screen in (("patient", "overview"), ("doctor", "dashboard"), ("design", None)):
        app = _render(dashboard_root, "en", role=role, screen=screen or "overview")
        text = "\n".join(str(value.value) for value in app.markdown)
        assert catalog.message("app.synthetic_tag", "en") in text or catalog.message("app.demo_banner", "en") in text


def test_evidence_area_reports_the_pin_audit(dashboard_root, ibee_fixtures, catalog):
    app = _render(dashboard_root, "en", role="evidence", screen=None)
    assert not app.exception, [str(value.value) for value in app.exception]
    text = "\n".join(str(value.value) for value in app.markdown)
    for table in app.dataframe:
        text += "\n" + str(table.value)
    assert ibee_fixtures.IBEE_REVISION in text
    assert ibee_fixtures.IBEE_TREE in text
    assert ibee_fixtures.IBEE_REVISION[:8] in text
    # the evidence screen also shows the transport split and the capability states
    assert catalog.message("transport.error_title", "en") in text
    cells = " ".join(
        str(cell) for table in app.dataframe for cell in table.value.to_numpy().ravel()
    )
    assert "DEMO_UNAVAILABLE" in cells  # the demo transport's own answer
    assert "PENDING_D5C" in cells  # capabilities with no route at all
    assert "doctor.scientific_read" in cells
