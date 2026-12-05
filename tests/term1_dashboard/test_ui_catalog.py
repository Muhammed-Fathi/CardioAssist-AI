"""UI03: the bilingual catalog and the separation from IBEE scientific text.

Rules under test:

* every UI key exists in both ``en`` and ``ar-EG`` and neither is empty;
* the UI catalog contains no scientific content: no score, no SHAP/LIME value,
  no threshold, no diagnosis, no percentage;
* the UI catalog is a *separate* document from the pinned IBEE catalog, and the
  two are never merged (no IBEE key is re-defined here);
* the Arabic is Egyptian colloquial product copy rather than a transliteration,
  and every string that contains Arabic also contains Latin technical terms
  where the contract requires them to stay Latin;
* switching language changes no scientific value.
"""
from __future__ import annotations

import re

import pytest

LANGUAGES = ("en", "ar-EG")
ARABIC = re.compile(r"[\u0600-\u06FF]")

#: Words that would turn a chrome string into a scientific or clinical claim.
FORBIDDEN_SCIENCE = (
    "risk of",
    "probability of having",
    "your risk",
    "diagnosis is",
    "you have",
    "disease risk",
    "percent risk",
    "threshold of",
)

#: Keys whose only content is a number/format placeholder: there is no prose to
#: translate, and the same template is correct in both directions.
FORMAT_ONLY_KEYS = frozenset({"design.value_numeric", "design.value_code"})

#: Keys that are deliberately the same Latin identifier in both languages.
LATIN_ONLY_KEYS = frozenset(
    {
        "doctor.scientific.reference_review_pending",
        "doctor.scientific.lime_certified",
        "app.read_only_tag",
        "evidence.sha",
        "common.value",
        "common.code",
        # UI-R2: a field name the served payload calls profile_sha256, kept
        # verbatim so a screenshot can be matched to the API response.
        "connected.profile.digest",
    }
)

#: Identifiers that must stay in Latin script in both languages.
LATIN_TOKENS = ("SHAP", "LIME", "PENDING_REVIEW", "calibrated_log_odds", "RESEARCH_ONLY", "STATUS_ONLY")


def test_every_key_is_translated(catalog):
    missing = []
    for key, entry in catalog.MESSAGES.items():
        for language in LANGUAGES:
            if not entry.get(language, "").strip():
                missing.append((key, language))
    assert missing == []


def test_no_key_has_a_stray_language(catalog):
    for key, entry in catalog.MESSAGES.items():
        assert set(entry) == set(LANGUAGES), f"{key} has languages {set(entry)}"


def test_arabic_entries_are_actually_arabic(catalog):
    """A copy-pasted English string would look translated but is not."""
    untranslated = []
    for key, entry in catalog.MESSAGES.items():
        arabic = entry["ar-EG"]
        if ARABIC.search(arabic):
            continue
        # A handful of keys are pure identifiers or glyphs on purpose.
        # Pure format templates and frozen identifiers are identical on purpose.
        if key in FORMAT_ONLY_KEYS or key in LATIN_ONLY_KEYS:
            continue
        if arabic in {"—", "PENDING_CLINICAL_CONTENT_REVIEW", "RESEARCH_ONLY", "DEMO — FABRICATED", "CERTIFIED"}:
            continue
        if re.fullmatch(r"[\W\d_]+", arabic):
            continue
        untranslated.append(key)
    assert untranslated == []


#: Every scientific phrase the catalog is allowed to contain, because it is
#: being *denied*. Keeping the list explicit means a new claim cannot slip in
#: unnoticed behind a familiar disclaimer.
ALLOWED_NEGATIONS = {
    ("design.score_disclaimer", "probability of having"),
    ("design.limit_not_probability", "percentage chance"),
}


def test_ui_catalog_carries_no_scientific_claim(catalog):
    offenders = []
    for key, entry in catalog.MESSAGES.items():
        for language, text in entry.items():
            lowered = text.lower()
            for phrase in FORBIDDEN_SCIENCE:
                if phrase in lowered and (key, phrase) not in ALLOWED_NEGATIONS:
                    offenders.append((key, language, phrase))
            assert "%" not in text, f"{key}/{language} contains a percentage"
            assert not re.search(r"\b0\.\d{3,}\b", text), f"{key}/{language} embeds a score"
    assert offenders == []


def test_negated_claims_are_still_negations(catalog):
    """Each allow-listed phrase sits in a sentence that denies the claim."""
    for key, phrase in ALLOWED_NEGATIONS:
        text = catalog.MESSAGES[key]["en"].lower()
        assert phrase in text, key
        assert "not" in text or "no " in text, key


def test_latin_technical_tokens_survive_translation(catalog):
    """Arabic copy must not transliterate a frozen identifier."""
    for key in ("doctor.scientific.shap_title", "doctor.scientific.lime_title", "patient.lifecycle.pending_is_not_accepted"):
        assert "SHAP" in catalog.message(key, "ar-EG") or "LIME" in catalog.message(key, "ar-EG") or "PENDING_REVIEW" in catalog.message(key, "ar-EG")


def test_ui_catalog_is_separate_from_the_ibee_catalog(catalog, fixtures_module):
    ibee = fixtures_module.ibee_messages()
    assert catalog.UI_CATALOG_VERSION == "cardioassist.term1.dashboard.ui_messages/v1"
    assert ibee["schema_version"] == "cardioassist.term1.explanation_messages/v1"
    assert catalog.UI_CATALOG_VERSION != ibee["schema_version"]
    # No IBEE message key may be re-implemented by the UI catalog.
    assert set(ibee["messages"]) & set(catalog.MESSAGES) == set()


def test_ibee_scientific_text_is_read_from_the_pinned_catalog(catalog, fixtures_module):
    """The UI must not carry its own copy of any IBEE sentence."""
    ui_blob = "\n".join(text for entry in catalog.MESSAGES.values() for text in entry.values())
    for key, entry in fixtures_module.ibee_messages()["messages"].items():
        for language in LANGUAGES:
            text = entry[language]
            if len(text) < 40:  # short labels can legitimately coincide
                continue
            assert text not in ui_blob, f"IBEE message {key}/{language} was duplicated into the UI catalog"


def _numbers(node):
    """Every numeric leaf of a scientific section, keyed by path.

    The localised prose differs by design (IBEE supplies it per language), so the
    invariant under test is that not one *number* moves.
    """
    out = {}

    def walk(value, path):
        if isinstance(value, dict):
            for key, item in value.items():
                walk(item, f"{path}.{key}")
        elif isinstance(value, list):
            for index, item in enumerate(value):
                walk(item, f"{path}[{index}]")
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            out[path] = value

    walk(node, "$")
    return out


def test_language_switch_changes_no_scientific_value(catalog, fixtures_module, contract):
    """Re-rendering the same payload in the other language keeps every number."""
    for scenario in fixtures_module.DOCTOR_SCENARIOS:
        en = fixtures_module.doctor_payload(scenario, "en")
        ar = fixtures_module.doctor_payload(scenario, "ar-EG")
        contract.assert_doctor_payload(en)
        contract.assert_doctor_payload(ar)
        assert (en["scientific"] is None) == (ar["scientific"] is None)
        if en["scientific"] is not None:
            assert _numbers(en["scientific"]) == _numbers(ar["scientific"]), scenario
        assert en["binding"] == ar["binding"]
        assert en["assessment"]["status"] == ar["assessment"]["status"]
        assert en["direction"] == "ltr"
        assert ar["direction"] == "rtl"


def test_direction_follows_language(catalog):
    assert catalog.direction("en") == "ltr"
    assert catalog.direction("ar-EG") == "rtl"
    with pytest.raises(ValueError):
        catalog.message("app.title", "fr")
    with pytest.raises(KeyError):
        catalog.message("no.such.key", "en")


def test_unknown_key_fails_loudly(catalog):
    with pytest.raises(KeyError):
        catalog.message("no.such.key", "en")


def test_missing_placeholder_argument_fails_loudly(catalog):
    """A template that needs a value must not silently render with a brace in it."""
    with pytest.raises(KeyError):
        catalog.message("doctor.review.recorded", "en")  # {decision} is required
    rendered = catalog.message("doctor.review.recorded", "en", decision="ACCEPTED")
    assert "{" not in rendered and "ACCEPTED" in rendered


def test_capture_script_labels_match_the_catalog(catalog, dashboard_root):
    """The screenshot harness hard-codes rendered labels; they must stay true."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "capture_screenshots", dashboard_root / "scripts" / "capture_screenshots.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)  # type: ignore[union-attr]

    for (role, language), labels in module.SCREEN_LABELS.items():
        for screen_key, label in labels.items():
            # the same text the app would render for that role/screen/language
            expected = {
                ("patient", "overview"): "patient.nav.overview",
                ("patient", "new_assessment"): "patient.nav.new_assessment",
                ("patient", "assessments"): "patient.nav.assessments",
                ("patient", "documents"): "patient.nav.documents",
                ("patient", "review"): "patient.nav.review",
                ("patient", "messages"): "patient.nav.messages",
                ("patient", "history"): "patient.nav.history",
                ("patient", "auth"): "patient.auth.title",
                ("doctor", "dashboard"): "doctor.nav.patients",
                ("doctor", "assessment"): "doctor.nav.assessments",
                ("doctor", "scientific"): "doctor.nav.scientific",
                ("doctor", "review"): "doctor.nav.review",
                ("doctor", "notifications"): "doctor.nav.notifications",
                ("doctor", "history"): "doctor.nav.history",
            }[(role, screen_key)]
            assert label == catalog.message(expected, language), (role, screen_key, language)
