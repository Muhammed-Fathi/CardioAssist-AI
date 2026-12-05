"""An isolated mock of the D5-C served application.

This is a *mock*, not an implementation: it speaks the request/response shapes of
the reviewed contract so the dashboard can be exercised end to end without a
database, a worker or a model. Every shape here is transcribed from the D5-C
source at ``da7c5ea4`` (``shared/contracts/term1/schemas/``,
``backend/app/term1_c3_doctor_workflow/validation.py``,
``backend/app/term1_c2_documents/api.py``).

What it deliberately reproduces, because the dashboard's honesty depends on it:

* login issues a session and states the role; a role is never taken from a
  client parameter;
* every authenticated route refuses a missing/unknown token with the fixed
  ``401`` envelope, and a wrong-role caller with ``403 forbidden``;
* ``POST /v1/assessments`` with ``input_mode="ocr_confirmed"`` answers
  ``403 ocr_inference_not_authorized`` *before* it looks at the panel payload;
* ``GET /v1/doctor/assessments/{id}/scientific-read`` answers ``200`` with
  ``research_output: null`` and ``scientific_presentation: WITHHELD_*`` rather
  than an error, and never returns a score to a patient;
* a review carries ``expected_review_state``/``expected_review_version`` and a
  stale expectation is ``409 review_conflict``;
* notification reads are version-CAS and replay idempotently.

It also supports fault injection (``fail_next``) so a test can prove that a
failed request produces an error state and not fabricated data.

Run standalone for a browser session::

    python -m tests.term1_dashboard.mock_d5c --port 8000
"""
from __future__ import annotations

import argparse
import hashlib
import json
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

CONTRACT_VERSION = "v1"
PANEL_ID = "da_a2_resting_v1"
PANEL_VERSION = "1.0.0"
ATTESTATIONS = ("PRIOR_IN_PERSON_VISIT_DEMO", "PRIOR_TELEHEALTH_VISIT_DEMO")
REASON_CODES = {
    "ACCEPTED": ("REVIEW_COMPLETE",),
    "REJECTED": ("OUT_OF_SCOPE", "UNSUPPORTED_INPUT", "DUPLICATE_OR_SUPERSEDED"),
    "REASSESSMENT_REQUESTED": (
        "INPUT_CLARIFICATION_REQUESTED",
        "DOCUMENT_CLARIFICATION_REQUESTED",
        "UPDATED_INFORMATION_REQUESTED",
    ),
}
EDUCATIONAL_ITEMS = (
    "REVIEW_FABRICATED_REPORT",
    "PRACTICE_INPUT_COMPLETENESS",
    "DISCUSS_DEMO_LIMITATIONS",
    "PREPARE_DEMO_FOLLOW_UP_QUESTIONS",
)
DOCUMENT_TEMPLATES = {
    "RESTING_CARDIAC_DEMO_REPORT": "CAI-DEMO-RESTING-CARDIAC-REPORT-V1",
    "UNRELATED_LAB_DEMO_REPORT": "CAI-DEMO-UNRELATED-LABS-V1",
}

#: The two accounts the mock knows. Both are synthetic; the passwords are
#: literals here because a mock has to accept *something*, and they are only ever
#: used by the verification scripts.
ACCOUNTS: dict[str, dict[str, Any]] = {
    "patient@cardioassist.local": {
        "password": "demo-patient-passphrase",
        "role": "patient",
        "user_id": "10000000-0000-4000-8000-000000000001",
        "profile_id": "10000000-0000-4000-8000-000000000002",
        "display_name": "Demo patient",
    },
    "doctor@cardioassist.local": {
        "password": "demo-doctor-passphrase",
        "role": "doctor",
        "user_id": "20000000-0000-4000-8000-000000000001",
        "profile_id": None,
        "display_name": "Dr. Demo Physician",
    },
    "admin@cardioassist.local": {
        "password": "demo-admin-passphrase",
        "role": "admin",
        "user_id": "30000000-0000-4000-8000-000000000001",
        "profile_id": None,
        "display_name": "Demo administrator",
        "password_change_required": False,
    },
    "newdoc@cardioassist.local": {
        "password": "demo-temp-passphrase",
        "role": "doctor",
        "user_id": "40000000-0000-4000-8000-000000000001",
        "profile_id": None,
        "display_name": "Dr. Temp Password",
        "password_change_required": True,
    },
}

PATIENT_ID = "10000000-0000-4000-8000-0000000000aa"
ASSIGNMENT_ID = "50000000-0000-4000-8000-0000000000aa"
DOCUMENT_ID = "60000000-0000-4000-8000-0000000000aa"
EXTRACTION_ID = "70000000-0000-4000-8000-0000000000aa"
NOTIFICATION_ID = "80000000-0000-4000-8000-0000000000aa"
PROFILE_ID = "90000000-0000-4000-8000-0000000000aa"


def _new_id() -> str:
    return str(uuid.uuid4())



# --------------------------------------------------------------- served payloads
#: The five-field panel, in the order the pinned snapshot records it.
PANEL: tuple[str, ...] = ("age", "sex", "cp", "trestbps", "restecg")

#: The pinned fixture score. It is the value the served result carries verbatim;
#: the dashboard prints it and never recomputes it.
FIXTURE_SCORE = 0.6547534606063192

#: The pinned fixture's SHAP attributions, straight from
#: ``data/ibee/presentation_input.json`` (``result.shap.attributions``).
SHAP_ATTRIBUTIONS: dict[str, float] = {
    "age": 0.2, "sex": -0.05, "cp": 0.1, "trestbps": 0.0, "restecg": 0.49,
}


def _result_view() -> dict[str, Any]:
    """``actual_integration.result_view`` — the real, flat scientific payload."""

    return {
        "contract_version": CONTRACT_VERSION,
        "result_id": "d1000000-0000-4000-8000-000000000001",
        "assessment_id": "d2000000-0000-4000-8000-000000000001",
        "snapshot_id": "a1000000-0000-4000-8000-000000000001",
        "panel_id": "da_a2_resting_v1",
        "panel_version": "1.0.0",
        "serving_eligibility": "RESEARCH_ONLY",
        "clinical_use_authorized": False,
        "score_interpretation": "RESEARCH_ONLY_NOT_INDIVIDUAL_CLINICAL_RISK",
        "raw_model_score": 0.598687660112452,
        "raw_model_log_odds": 0.4,
        "calibrated_research_score": FIXTURE_SCORE,
        "calibrated_log_odds": 0.64,
        "calibration_meta": {"method": "platt", "population": "synthetic_demo"},
        "shap": {
            "method": "linear_shap_interventional",
            "model_family": "l2_logistic_regression",
            "faithful_to_model_family": True,
            "synthetic_placeholder": False,
            "additive_on_calibrated_probability": False,
            "linked_probability_value": FIXTURE_SCORE,
            "scale": "calibrated_log_odds",
            "explained_quantity": "calibrated_log_odds",
            "base_value": -0.1,
            "attributions": dict(SHAP_ATTRIBUTIONS),
            "target": 0.64,
            "sum_check_passed": True,
            "max_abs_discrepancy": 0.0,
        },
        "lime_status": "UNAVAILABLE",
        "lime": None,
        "lime_meta": {"reason": "not_produced_for_the_fixture"},
        "fold_dispersion": {"describe": "descriptive_cv_split_sensitivity_only"},
        "limitations": [
            "RESEARCH_ONLY output: not approved for clinical diagnosis, triage, "
            "treatment, or patient self-assessment.",
            "SHAP attributions are not additive in calibrated probability units.",
        ],
        "result_sha256": "c" * 64,
        "published_at": "2026-12-02T09:05:00Z",
        "model_id": "cardioassist_ibee_fabricated_presentation_fixture",
        "model_version": "test-v1",
        "protocol_id": "CAI-IBEE-FABRICATED-PRESENTATION-TEST-V1",
        "execution_profile": "IBEE_FABRICATED_PRESENTATION_TEST_ONLY",
        "bundle_dir_name": "cad_tabular_demo_bundle",
    }


def _presentation(language: str) -> dict[str, Any]:
    """One served IBEE presentation projection (``scientific`` + the KB cards)."""

    arabic = language == "ar-EG"
    return {
        "schema_version": "presentation/1",
        "language": language,
        "direction": "rtl" if arabic else "ltr",
        "role": "doctor",
        "presentation_status": "PRESENTED_FIXTURE",
        "fixture_status": "FABRICATED_FIXTURE",
        "content_review_notice": "PROTOTYPE_COPY_PENDING_CLINICAL_CONTENT_REVIEW",
        "scientific": _result_view(),
        "feature_explanations": [
            {
                "feature_id": "age",
                "general_medical_relevance": (
                    "العمر عامل من عوامل كتير ممكن الطبيب ياخدها في الاعتبار، والعمر لوحده مش بيحدد حالة."
                    if arabic else
                    "Age is one factor among several; age alone cannot establish a condition."
                ),
                "heart_relationship": (
                    "المدخل ده مش بيوصف حالة قلب فرد معين."
                    if arabic else
                    "This input does not describe the condition of an individual heart."
                ),
            }
        ],
        "overall_explanation": (
            "شرح تعليمي مبني على نتيجة بحثية مُصطنعة." if arabic
            else "An educational explanation over a fabricated research result."
        ),
        "notices": ["RESEARCH_ONLY"],
    }



# ---------------------------------------------------- patient scientific read
#: These builders produce **explicitly labelled mock/test artifacts**. They are
#: not, and must never be presented as, authorized original-model output: the
#: provenance block says so, and every surface that shows them says so too.
PATIENT_B_SCHEMA_VERSION = "cardioassist.term1.explanation_patient_b/v2"

#: The served research score of the *patient B* mock document. Distinct from the
#: doctor fixture's ``FIXTURE_SCORE`` above; the client only formats it.
PATIENT_B_FIXTURE_SCORE = 0.7314

#: The five cards, in the schema's fixed order. Numbers are the pinned fixture's
#: SHAP attributions, converted to shares exactly as IBEE-R2 does it, and are
#: served — never recomputed by the client.
_CARD_INPUTS: dict[str, dict[str, Any]] = {
    "age": {"value": 52, "unit": "years", "display": "52",
            "verified": None, "signed": 0.2},
    "sex": {"value": 1, "unit": None, "display": "Male (source code 1)",
            "verified": "Male (source code 1)", "signed": -0.05},
    "cp": {"value": 2, "unit": None, "display": "Atypical angina (source code 2)",
           "verified": "Atypical angina (source code 2)", "signed": 0.1},
    "trestbps": {"value": 130, "unit": "mmHg", "display": "130",
                 "verified": None, "signed": 0.0},
    "restecg": {"value": 1, "unit": None, "display": "Source code 1",
                "verified": "Normal (source code 1)", "signed": 0.49},
}

_CARD_LABELS: dict[str, tuple[str, str]] = {
    "age": ("Age", "السن"),
    "sex": ("Sex code", "كود الجنس"),
    "cp": ("Chest-pain category code", "كود نوع ألم الصدر"),
    "trestbps": ("Resting blood pressure on admission", "ضغط الدم وقت الراحة عند الدخول"),
    "restecg": ("Resting ECG category code", "كود نتيجة رسم القلب وقت الراحة"),
}

_CARD_MEANING: dict[str, tuple[str, str]] = {
    "age": ("The age recorded for this synthetic input, in years.",
            "السن المسجّل للمدخل الاصطناعي ده، بالسنين."),
    "sex": ("The sex code recorded by the source panel.",
            "كود الجنس المسجّل في لوحة المصدر."),
    "cp": ("The chest-pain category code recorded by the source panel.",
           "كود نوع ألم الصدر المسجّل في لوحة المصدر."),
    "trestbps": ("The resting blood-pressure value recorded at admission.",
                 "قيمة ضغط الدم وقت الراحة المسجّلة عند الدخول."),
    "restecg": ("The resting ECG category code recorded by the source panel.",
                "كود نتيجة رسم القلب وقت الراحة المسجّل في لوحة المصدر."),
}

_CARD_RELEVANCE: dict[str, tuple[str, str]] = {
    "age": ("Age is one of several factors clinicians may consider when thinking about "
            "cardiovascular health; age alone cannot establish a condition.",
            "السن عامل من عوامل كتير ممكن الطبيب ياخدها في الاعتبار وهو بيفكر في صحة القلب؛ والسن لوحده مش بيثبت وجود مرض."),
    "sex": ("Sex can be considered alongside many other factors in cardiovascular "
            "research and care; it should not be used alone to infer a diagnosis.",
            "الجنس ممكن يتاخد في الاعتبار مع عوامل تانية كتير في أبحاث ورعاية القلب؛ ومينفعش يتستخدم لوحده لاستنتاج تشخيص."),
    "cp": ("Chest-pain information can be part of a clinician's broader assessment, "
           "but a category code is not a diagnosis.",
           "معلومات ألم الصدر ممكن تكون جزء من تقييم الطبيب الأوسع، بس الكود مش تشخيص."),
    "trestbps": ("Blood pressure is one measurement clinicians may consider with other "
                 "findings; one reading does not define a condition.",
                 "ضغط الدم قياس واحد ممكن الطبيب ياخده مع نتايج تانية؛ وقراية واحدة مش بتحدد حالة."),
    "restecg": ("A resting ECG category can be part of a broader assessment, and a "
                "source code is not a clinical conclusion.",
                "نتيجة رسم القلب وقت الراحة ممكن تكون جزء من تقييم أوسع، والكود مش استنتاج إكلينيكي."),
}

_CARD_BODY: dict[str, tuple[str, str]] = {
    "age": ("Cardiovascular conditions show different patterns across ages, but this "
            "input does not describe an individual heart.",
            "أمراض القلب والأوعية بتظهر بأنماط مختلفة مع اختلاف السن، بس المدخل ده مش بيوصف قلب شخص معين."),
    "sex": ("Heart and vessel conditions can differ between groups, but this code says "
            "nothing about one person's heart.",
            "أمراض القلب والأوعية ممكن تختلف بين المجموعات، بس الكود ده مش بيقول حاجة عن قلب شخص واحد."),
    "cp": ("Chest pain can have many causes, cardiac and non-cardiac; this code records "
           "a category only.",
           "ألم الصدر ليه أسباب كتير قلبية وغير قلبية؛ والكود ده بيسجّل فئة بس."),
    "trestbps": ("Blood pressure relates to how hard the heart and vessels work, but a "
                 "single recorded value is not a diagnosis.",
                 "ضغط الدم متعلق بمجهود القلب والأوعية، بس قيمة واحدة مسجّلة مش تشخيص."),
    "restecg": ("Resting electrical activity reflects how the heart conducts signals, "
                "and a category code is not an interpretation of one heart.",
                "النشاط الكهربي وقت الراحة بيعكس طريقة توصيل القلب للإشارات، والكود مش تفسير لقلب معين."),
}

_CARD_LIMITS: dict[str, tuple[str, str]] = {
    "age": ("The recorded age is a model input, not a diagnosis or a personal risk estimate.",
            "السن المسجّل مدخل للموديل، مش تشخيص ولا تقدير خطورة شخصية."),
    "sex": ("The code is source-specific and must not be read as a clinical conclusion.",
            "الكود خاص بالمصدر ومينفعش يتقري كاستنتاج إكلينيكي."),
    "cp": ("Keep the source code exactly as recorded; do not convert it into a diagnosis.",
           "سيب كود المصدر زي ما اتسجل بالظبط؛ ومتحوّلهوش لتشخيص."),
    "trestbps": ("One historical reading is not a blood-pressure diagnosis or a trend.",
                 "قراية تاريخية واحدة مش تشخيص لضغط الدم ولا اتجاه."),
    "restecg": ("The code is source-specific and not an ECG interpretation.",
                "الكود خاص بالمصدر ومش تفسير لرسم القلب."),
}

_FEATURE_SHARE_TEXT: dict[str, tuple[str, str]] = {
    "positive": ("This feature's model attribution points toward higher model output, "
                 "relative to the model reference background.",
                 "إسهام العنصر ده في الموديل بيتجه ناحية مخرجات أعلى، نسبةً لمرجع الموديل."),
    "negative": ("This feature's model attribution points toward lower model output, "
                 "relative to the model reference background.",
                 "إسهام العنصر ده في الموديل بيتجه ناحية مخرجات أقل، نسبةً لمرجع الموديل."),
    "neutral": ("This feature has exactly zero model attribution for this assessment.",
                "إسهام العنصر ده في الموديل صفر بالظبط للتقييم ده."),
}


def _direction_of(signed: float) -> str:
    if signed > 0:
        return "positive"
    if signed < 0:
        return "negative"
    return "neutral"


def _patient_b_document(language: str) -> dict[str, Any]:
    """One schema-valid IBEE-R2 patient document, labelled as a test artifact."""

    arabic = language == "ar-EG"
    total = sum(abs(item["signed"]) for item in _CARD_INPUTS.values())
    ranked = sorted(
        ((feature, abs(item["signed"])) for feature, item in _CARD_INPUTS.items()),
        key=lambda pair: (-pair[1], pair[0]),
    )
    ranks = {feature: position for position, (feature, magnitude) in enumerate(ranked, start=1)
             if magnitude > 0}
    cards = []
    for feature in ("age", "sex", "cp", "trestbps", "restecg"):
        values = _CARD_INPUTS[feature]
        direction = _direction_of(values["signed"])
        share = round(abs(values["signed"]) / total, 16) if total else 0.0
        label_en, label_ar = _CARD_LABELS[feature]
        cards.append(
            {
                "feature_id": feature,
                "label": label_ar if arabic else label_en,
                "what_this_feature_means": _CARD_MEANING[feature][1 if arabic else 0],
                "submitted_value": {
                    "state": "present",
                    "display": values["display"],
                    "value": values["value"],
                    "unit": values["unit"],
                    "verified_category_description": values["verified"],
                    "missing_reason": None,
                    "provenance": "synthetic_demo_patient_manual",
                },
                "general_medical_relevance": {
                    "text": _CARD_RELEVANCE[feature][1 if arabic else 0],
                    "is_model_attribution": False,
                },
                "cardiovascular_body_relevance": {
                    "text": _CARD_BODY[feature][1 if arabic else 0],
                    "is_model_attribution": False,
                },
                "model_contribution": {
                    "attribution_method": "SHAP",
                    "direction": direction,
                    "direction_text": _FEATURE_SHARE_TEXT[direction][1 if arabic else 0],
                    "relative_magnitude": share,
                    "relative_absolute_attribution_share": share,
                    "relative_magnitude_definition": (
                        "absolute model-attribution magnitude / sum of absolute "
                        "model-attribution magnitudes for all five panel features"
                    ),
                    "rank_among_nonzero_contributions": ranks.get(feature),
                    "tie_group": None,
                    "strength": "zero" if direction == "neutral" else "nonzero",
                    "reference_background": "MODEL_REFERENCE_BACKGROUND",
                    "relative_share_text": (
                        f"{feature}: relative absolute attribution share "
                        f"{share:.6f}, rank "
                        f"{ranks.get(feature) if ranks.get(feature) is not None else '—'}"
                    ),
                },
                "limitations": [_CARD_LIMITS[feature][1 if arabic else 0]],
                "knowledge_references": [
                    {
                        "organization": "Centers for Disease Control and Prevention",
                        "title": "Heart Disease Risk Factors",
                        "url": "https://www.cdc.gov/heart-disease/risk-factors/index.html",
                        "accessed": "2026-12-02",
                        "content_review_status": "PENDING_CLINICAL_CONTENT_REVIEW",
                    }
                ],
            }
        )
    top = [feature for feature, magnitude in ranked[:3] if magnitude > 0]
    names = ", ".join(
        (_CARD_LABELS[feature][1] if arabic else _CARD_LABELS[feature][0]) for feature in top
    )
    return {
        "schema_version": PATIENT_B_SCHEMA_VERSION,
        "language": language,
        "direction": "rtl" if arabic else "ltr",
        "knowledge_base_version": "cardioassist.term1.explanation_knowledge_base/v1",
        "message_catalog_version": "cardioassist.term1.explanation_messages/v1",
        "role": "patient",
        "presentation_status": "PATIENT_B_SCIENTIFIC_RESEARCH_PRESENTATION",
        "patient_display_state": "SCIENTIFIC_RESEARCH_ONLY",
        "semantic_parity": {
            "catalog_version": "cardioassist.term1.explanation_messages/v1",
            "feature_order": ["age", "sex", "cp", "trestbps", "restecg"],
            "numeric_values_are_locale_invariant": True,
            "attribution_directions_are_locale_invariant": True,
            "direction_vocabulary": ["positive", "negative", "neutral"],
            "parity_status": "ENGLISH_EGYPTIAN_ARABIC_SEMANTIC_PARITY_REQUIRED",
        },
        "attribution_semantics": {
            "reference_background": "MODEL_REFERENCE_BACKGROUND",
            "direction_boundary": "MODEL_RELATIVE_DIRECTION_NOT_MEDICAL_DIRECTION",
            "share_definition": (
                "absolute model-attribution magnitude / sum of absolute model-attribution "
                "magnitudes for all five panel features"
            ),
            "text": (
                "الإسهام بيتقاس نسبةً لمرجع الموديل، والاتجاه اتجاه الموديل مش اتجاه طبي."
                if arabic else
                "Contributions are measured relative to the model reference background; "
                "the direction is a model direction, not a medical one."
            ),
        },
        "research_score": {
            "value": PATIENT_B_FIXTURE_SCORE,
            "scale": {"name": "zero_to_one_research_score", "minimum": 0, "maximum": 1},
            "interpretation": "RESEARCH_ONLY_NOT_INDIVIDUAL_CLINICAL_RISK",
            "accessible_explanation": (
                "مخرجات موديل بحثي تعليمي: القيمة على مقياس من صفر لواحد، ومش احتمال ولا نسبة خطورة شخصية."
                if arabic else
                "Educational research-model output on a zero-to-one scale. It is not a "
                "probability and not a personal risk percentage."
            ),
        },
        "overall_explanation": {
            "text": (
                f"أكبر المساهمات المطلقة في نتيجة الموديل دي هي: {names}. الاتجاهات دي نسبةً لمرجع الموديل، ومش معناها اتجاه طبي."
                if arabic else
                f"The largest absolute contributors in this model result are: {names}. "
                "Directions are relative to the model reference background, not a medical direction."
            ),
            "contributor_summary": [
                {"feature_id": feature, "direction": _direction_of(_CARD_INPUTS[feature]["signed"]),
                 "rank": ranks[feature]}
                for feature in top
            ],
            "attribution_boundary": "MODEL_RELATIVE_DIRECTION_NOT_MEDICAL_DIRECTION",
        },
        "feature_cards": cards,
        "limitations": [
            ("مخرجات تعليمية بحثية فقط: غير معتمدة للتشخيص أو الفرز أو العلاج أو التقييم الذاتي للمريض."
             if arabic else
             "Research-only educational output: not approved for diagnosis, triage, "
             "treatment, or patient self-assessment."),
            ("القيمة من صفر لواحد مش احتمال شخصي ولا فئة خطورة ولا تشخيص."
             if arabic else
             "The zero-to-one value is not a personal probability, a risk band or a diagnosis."),
            ("إسهامات العناصر على مقياس لوغ-أودز معايَر ومش قابلة للجمع كاحتمالات."
             if arabic else
             "Feature contributions use a calibrated log-odds scale and are not additive "
             "as probabilities."),
            ("حالة LIME مجرد بديل محلي؛ جودة محجوبة مش بتتحول لأوزان مخترعة."
             if arabic else
             "LIME is a local-surrogate status only; withheld quality must not become "
             "invented weights."),
            ("MOCK/TEST ARTIFACT: this document was produced by the dashboard's isolated "
             "mock deployment for contract verification, not by an authorized model."
             if not arabic else
             "قطعة اختبار: المستند ده انتجته بيئة محاكاة معزولة للتحقق من العقد، ومش من موديل مصرّح بيه."),
        ],
        "lime": {
            "availability": "CERTIFIED",
            "status_text": (
                "LIME متاح لأن العقد الحالي حدّد إن التقرير المحلي اجتاز شرط الجودة. الأوزان مش معروضة."
                if arabic else
                "LIME is available because the existing contract marked this local "
                "explanation as quality-met. Weights are not exposed."
            ),
            "weights_exposed": False,
        },
        "provenance": {
            "evidence_class": "GENUINE_EDUCATIONAL_INFERENCE",
            "upstream_verified": True,
            "synthetic_inputs": True,
            "input_source": "synthetic_demo_patient_manual",
            "ocr_is_not_clinician_verified": False,
            "clinical_use_status": "UNSUPPORTED_AND_UNAUTHORIZED",
            "text": (
                "مدخلات اصطناعية، واستدلال تعليمي بحثي فقط. الاستخدام الإكلينيكي غير مدعوم وغير مصرّح بيه."
                if arabic else
                "Synthetic inputs, educational research inference only. Clinical use is "
                "unsupported and unauthorized."
            ),
        },
        "source": {
            "kind": "synthetic_demo_patient_manual",
            "mode": "manual",
            "synthetic_demo": True,
            "text": (
                "القيم دخلت يدويًا كمدخلات اصطناعية للعرض التجريبي."
                if arabic else
                "The values were entered manually as synthetic demonstration inputs."
            ),
            "ocr_is_not_clinician_verified": False,
        },
        "doctor_review": {
            "state": "NOT_REVIEWED",
            "version": 0,
            "text": (
                "مراجعة الطبيب لسه معلّقة. العرض ده مش معناه إن طبيب قبل النتيجة."
                if arabic else
                "Doctor review is pending. This presentation does not mean a doctor has "
                "accepted the result."
            ),
        },
        "notices": [
            ("MOCK/TEST ARTIFACT — عقد المريض العلمي للتحقق فقط." if arabic
             else "MOCK/TEST ARTIFACT — patient scientific contract verification only."),
            ("نص المعرفة الطبية محتاج مراجعة محتوى إكلينيكي قبل الاستخدام الواقعي."
             if arabic else
             "Medical knowledge text requires clinical-content review before real-world use."),
        ],
    }


def _status_only_document(assessment_id: str, language: str) -> dict[str, Any]:
    """Shape A: IBEE-R2's status-only patient presentation, schema-valid.

    This is ``cardioassist.term1.explanation_presentation/v1`` with
    ``role: patient`` — the exact document IBEE-R2's own schema forces for a
    patient whose Display B is unauthorized: an empty binding, zero feature
    cards, and a null ``scientific``/``overall_explanation``/``result_binding``.
    It carries no score, no attribution and no identifier.
    """

    arabic = language == "ar-EG"
    row = STATE.assessments.get(assessment_id) if STATE is not None else None
    status_code = (row or {}).get("status", "PENDING_REVIEW")
    review_state = (row or {}).get("review_state", "NOT_REVIEWED")
    review_version = (row or {}).get("review_version", 0)
    return {
        "schema_version": "cardioassist.term1.explanation_presentation/v1",
        "language": language,
        "direction": "rtl" if arabic else "ltr",
        "knowledge_base_version": "cardioassist.term1.explanation_knowledge_base/v1",
        "message_catalog_version": "cardioassist.term1.explanation_messages/v1",
        "role": "patient",
        "assessment": {
            "status": status_code,
            "reason_code": None,
            "review": {
                "state": review_state,
                "version": review_version,
                "text": (
                    "مراجعة الطبيب لسه معلّقة." if arabic else "Doctor review is pending."
                ),
            },
        },
        "binding": {},
        "source": {
            "kind": "synthetic_demo_patient_manual",
            "mode": "manual",
            "synthetic_demo": True,
            "text": (
                "القيم دخلت يدويًا كمدخلات اصطناعية للعرض التجريبي."
                if arabic else
                "The values were entered manually as synthetic demonstration inputs."
            ),
            "ocr_is_not_clinician_verified": False,
        },
        "fixture_notice": (
            "MOCK/TEST ARTIFACT — قطعة اختبار من بيئة محاكاة معزولة."
            if arabic else
            "MOCK/TEST ARTIFACT — produced by the isolated mock deployment."
        ),
        "content_review_notice": (
            "النص محتاج مراجعة محتوى إكلينيكي." if arabic else
            "Copy requires clinical-content review."
        ),
        "presentation_status": "PATIENT_DISPLAY_UNAUTHORIZED",
        "patient_display_state": "STATUS_ONLY",
        "status": {
            "code": status_code,
            "text": (
                "الحالة من الباك إند؛ مفيش درجة ولا إسهام معروض."
                if arabic else
                "Status from the backend; no score and no attribution is displayed."
            ),
            "assessment_status": status_code,
            "evidence_classification": {
                "class": "FABRICATED_FIXTURE",
                "trusted_upstream": True,
                "basis": "repository_pinned_fabricated_presentation_fixture",
            },
        },
        "feature_explanations": [],
        "overall_explanation": None,
        "scientific": None,
        "result_binding": None,
        "notices": [
            ("المريض بيشوف الحالة بس. مفيش درجة ولا إسهام معروض."
             if arabic else
             "The patient sees status only. No score and no attribution is displayed.")
        ],
    }


#: Set by the handler factory so the status-only document can report the seeded
#: assessment without the builders needing a server reference.
STATE: MockState | None = None


class MockState:
    """All mutable state, so a test can inspect and perturb it."""

    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self.sessions: dict[str, str] = {}  # token -> email
        self.revoked: set[str] = set()
        self.reviews: dict[str, dict[str, Any]] = {}
        self.notifications = [
            {
                "notification_id": NOTIFICATION_ID,
                "type": "system_review_recorded",
                "message_id": "81000000-0000-4000-8000-000000000001",
                "delivery_state": "DELIVERED",
                "version": 0,
                "created_at": "2026-12-02T09:00:00Z",
                "read_at": None,
            }
        ]
        self.messages: list[dict[str, Any]] = []
        self.assessments: dict[str, dict[str, Any]] = {}
        self.documents: dict[str, dict[str, Any]] = {}
        self.extractions: dict[str, dict[str, Any]] = {}
        self.review_requests = 0
        self.follow_up_requests = 0
        self.scientific_reads = 0
        self.fail_next: set[str] = set()
        self.scientific_withheld = False
        # ``None`` models the upstream's three-way provenance: the served
        # envelope may report ``values_are_fabricated: null``. ``scientific_tristate``
        # toggles that state so the screen's `null` rendering can be exercised.
        self.scientific_fabricated: bool | None = True
        self.scientific_tristate = False
        self.ocr_template_supported = True
        # -- the patient scientific-read route (Central-authorized, pending) -----
        #: ``pending``    -> 404 not_served (the pinned inventory has no route)
        #: ``status_only``-> the ordinary patient projection
        #: ``r2``        -> a validated IBEE-R2 patient document
        #: ``malformed`` / ``unknown_version`` / ``schema_invalid`` / ``not_object``
        #: ``forbidden`` / ``error``
        self.patient_science_mode = "pending"  # see the modes listed above
        self.patient_science_language: str | None = None
        self.patient_science_requests = 0
        self.lock = threading.Lock()

    # -- helpers -----------------------------------------------------------
    def seed_ready_assessment(self) -> str:
        assessment_id = _new_id()
        self.assessments[assessment_id] = {
            "contract_version": CONTRACT_VERSION,
            "assessment_id": assessment_id,
            "assignment_id": ASSIGNMENT_ID,
            "health_profile_id": PROFILE_ID,
            "snapshot_id": "a1000000-0000-4000-8000-000000000001",
            "snapshot_sha256": "a" * 64,
            "panel_id": PANEL_ID,
            "panel_version": PANEL_VERSION,
            "source_contract_version": "term1.c2.intake/v1",
            "status": "PENDING_REVIEW",
            "reason_code": None,
            "review_state": "NOT_REVIEWED",
            "review_version": 0,
            "source_kind": "synthetic_demo_patient_manual",
            "research_output": None,
            "inputs": {"age": 58, "sex": 1, "cp": 3, "trestbps": None, "restecg": None},
            "units": {"age": "years"},
            "missing_reasons": {"trestbps": "not_measured", "restecg": "not_measured"},
            "created_at": "2026-12-02T09:05:00Z",
        }
        return assessment_id


def _error_payload(code: str, message: str, details: Any = None) -> dict[str, Any]:
    error: dict[str, Any] = {"code": code, "message": message}
    if details is not None:
        error["details"] = details
    return {"contract_version": CONTRACT_VERSION, "error": error}


def _handler_factory(state: MockState):
    global STATE
    STATE = state

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):  # keep the test output readable
            return

        # -- plumbing ------------------------------------------------------
        def _send(self, status: int, payload: dict[str, Any], extra: dict[str, str] | None = None):
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            for key, value in (extra or {}).items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(raw)

        def _send_bytes(self, status: int, raw: bytes, media_type: str):
            self.send_response(status)
            self.send_header("Content-Type", media_type)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _error(self, status: int, code: str, message: str, details: Any = None):
            self._send(status, _error_payload(code, message, details))

        def _body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b""
            if not raw:
                return {}
            try:
                parsed = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                return {}
            return parsed if isinstance(parsed, dict) else {}

        def _path(self) -> str:
            return self.path.split("?", 1)[0]

        def _query(self) -> dict[str, str]:
            if "?" not in self.path:
                return {}
            from urllib.parse import parse_qs

            return {key: values[0] for key, values in parse_qs(self.path.split("?", 1)[1]).items()}

        def _record(self, method: str, body: Any = None) -> None:
            with state.lock:
                state.requests.append(
                    {
                        "method": method,
                        "path": self._path(),
                        "query": self._query(),
                        "body": body,
                        "auth": bool(self.headers.get("Authorization")),
                        "idempotency": self.headers.get("Idempotency-Key"),
                        "content_type": self.headers.get("Content-Type"),
                    }
                )

        def _actor(self) -> dict[str, Any] | None:
            header = self.headers.get("Authorization") or ""
            token = header[7:] if header.startswith("Bearer ") else ""
            email = state.sessions.get(token)
            if not token or email is None or token in state.revoked:
                return None
            return {"email": email, "token": token, **ACCOUNTS[email]}

        def _require(self, role: str | None = None) -> dict[str, Any] | None:
            actor = self._actor()
            if actor is None:
                self._error(401, "invalid_session", "authentication required")
                return None
            if actor.get("password_change_required") and role is not None:
                self._error(403, "password_change_required", "a new password is required first")
                return None
            if role is not None and actor["role"] != role:
                self._error(403, "forbidden", "forbidden")
                return None
            return actor

        # -- verbs ---------------------------------------------------------

        # -- the patient scientific read (pending route) --------------------
        def _patient_science(self, path: str):
            actor = self._require("patient")
            if actor is None:
                return
            if state.patient_science_mode == "pending":
                # The pinned D5-D inventory does not contain this route; a real
                # deployment answers 404, and the client must show the pending
                # state rather than a fixture.
                return self._error(404, "not_served", "this route is not served by the pinned deployment")
            assessment_id = path.split("/")[4]
            if state.patient_science_mode == "forbidden":
                return self._error(403, "patient_display_b_not_authorized",
                                   "patient display B is not authorized")
            if state.patient_science_mode == "error":
                return self._error(500, "internal_error", "injected failure")
            language = self._query().get("language") or "en"
            with state.lock:
                state.patient_science_requests += 1
                state.patient_science_language = language
            if state.patient_science_mode == "status_only":
                return self._send(200, _status_only_document(assessment_id, language))
            if state.patient_science_mode == "malformed":
                raw = b'{"schema_version": "cardioassist.term1.explanation_patient_b/v2",'
                return self._send_bytes(200, raw, "application/json")
            if state.patient_science_mode == "not_object":
                return self._send_bytes(200, b'["not", "a", "document"]', "application/json")
            if state.patient_science_mode in ("unknown_version", "unknown_schema_version"):
                document = _patient_b_document(language)
                document["schema_version"] = "cardioassist.term1.explanation_patient_b/v3"
                return self._send(200, document)
            if state.patient_science_mode == "schema_invalid":
                document = _patient_b_document(language)
                # A realistic near-miss: four cards instead of five.
                document["feature_cards"] = document["feature_cards"][:4]
                return self._send(200, document)
            if state.patient_science_mode == "r2":
                return self._send(200, _patient_b_document(language))
            return self._error(500, "internal_error", f"unknown mode {state.patient_science_mode}")

        def do_GET(self):  # noqa: N802
            self._record("GET")
            if state.fail_next:
                code = state.fail_next.pop()
                return self._error(503 if code != "401" else 401, code,
                                   "injected fault for the transport test")
            path = self._path()
            if path.startswith("/v1/me/assessments/") and path.endswith("/scientific-read"):
                return self._patient_science(path)
            if path == "/health":
                return self._send(200, {"status": "ok", "contract_version": CONTRACT_VERSION})
            if path == "/v1/auth/me":
                actor = self._require()
                if actor is None:
                    return
                return self._send(200, {
                    "contract_version": CONTRACT_VERSION,
                    "user_id": actor["user_id"],
                    "role": actor["role"],
                    "status": "ACTIVE",
                    "profile_id": actor.get("profile_id"),
                    "email": actor["email"],
                    "display_name": actor["display_name"],
                    "password_change_required": bool(actor.get("password_change_required")),
                })
            if path == "/v1/me/assignments":
                if self._require("patient") is None:
                    return
                return self._send(200, {
                    "contract_version": CONTRACT_VERSION,
                    "assignments": [
                        {"assignment_id": ASSIGNMENT_ID, "doctor_label": "Dr. Demo Physician",
                         "active": True, "assigned_at": "2026-12-01T09:00:00Z"}
                    ],
                })
            if path == "/v1/doctor/patients":
                if self._require("doctor") is None:
                    return
                return self._send(200, {
                    "contract_version": CONTRACT_VERSION,
                    "items": [{"assignment_id": ASSIGNMENT_ID, "patient_label": "DEMO-SUBJECT-4F2A91C7",
                               "active": True}],
                    "next_cursor": None,
                })
            if path == "/v1/doctor/assignments/" + ASSIGNMENT_ID + "/assessments":
                if self._require("doctor") is None:
                    return
                items = [
                    {"assessment_id": key, "assignment_id": ASSIGNMENT_ID, "status": row["status"],
                     "review_state": row["review_state"], "review_version": row["review_version"],
                     "created_at": row["created_at"]}
                    for key, row in state.assessments.items()
                ]
                return self._send(200, {"contract_version": CONTRACT_VERSION, "items": items,
                                        "next_cursor": None})
            if path == "/v1/me/health-profile":
                if self._require("patient") is None:
                    return
                return self._send(200, {
                    "contract_version": CONTRACT_VERSION,
                    "health_profile_id": PROFILE_ID,
                    "version_number": 2,
                    "status": "COMPLETE",
                    "panel_id": PANEL_ID,
                    "panel_version": PANEL_VERSION,
                    "schema_version": "term1.c2.profile/v1",
                    "inputs": {"age": 58, "sex": 1, "cp": 3, "trestbps": 142, "restecg": None},
                    "units": {"age": "years", "trestbps": "mmHg"},
                    "missing_reasons": {"restecg": "not_measured"},
                    "provenance": {"source_contract_version": "term1.c2.intake/v1",
                                   "source_kind": "synthetic_demo_patient_manual"},
                    "profile_sha256": "b" * 64,
                    "created_at": "2026-12-01T10:00:00Z",
                })
            if path == "/v1/me/assessments":
                if self._require("patient") is None:
                    return
                items = [
                    {"assessment_id": key, "assignment_id": row["assignment_id"],
                     "attempt_id": "c1000000-0000-4000-8000-000000000001",
                     "panel_id": PANEL_ID, "panel_version": PANEL_VERSION,
                     "status": row["status"], "reason_code": row["reason_code"],
                     "source_kind": row["source_kind"], "review_state": row["review_state"],
                     "created_at": row["created_at"]}
                    for key, row in state.assessments.items()
                ]
                return self._send(200, {"contract_version": CONTRACT_VERSION, "items": items,
                                        "next_cursor": None})
            if path.startswith("/v1/assessments/") and path.count("/") == 3:
                if self._require() is None:
                    return
                assessment_id = path.rsplit("/", 1)[-1]
                row = state.assessments.get(assessment_id)
                if row is None:
                    return self._error(404, "assessment_not_found", "assessment not found")
                # Patient and doctor both get the S2 detail; research_output is
                # null for every role in this contract.
                payload = dict(row)
                payload["research_output"] = None
                return self._send(200, payload)
            if path.endswith("/scientific-read"):
                if self._require("doctor") is None:
                    return
                assessment_id = path.split("/")[4] if path.startswith("/v1/doctor/assessments/") \
                    else path.split("/")[-2]
                row = state.assessments.get(assessment_id)
                if row is None:
                    return self._error(404, "assessment_not_found", "assessment not found")
                with state.lock:
                    state.scientific_reads += 1
                if state.scientific_withheld:
                    return self._send(200, {
                        "contract_version": CONTRACT_VERSION,
                        "assessment_id": assessment_id,
                        "assignment_id": row["assignment_id"],
                        "snapshot_id": row["snapshot_id"],
                        "snapshot_sha256": row["snapshot_sha256"],
                        "status": row["status"],
                        "review_state": row["review_state"],
                        "review_version": row["review_version"],
                        "current_result_id": None,
                        "source_kind": row["source_kind"],
                        "presentation_evidence_class": "STATUS_ONLY",
                        "evidence_is_trusted_upstream": False,
                        "evidence_basis": "no_scientific_payload",
                        "values_are_fabricated": None,
                        "scientific_presentation": "WITHHELD_NO_RESULT",
                        "research_output": None,
                        "explanations": None,
                    })
                fabricated = None if state.scientific_tristate else bool(state.scientific_fabricated)
                presentation_key = "PRESENTED_FABRICATED" if fabricated else "WITHHELD_UNVERIFIED"
                return self._send(200, {
                    "contract_version": CONTRACT_VERSION,
                    "assessment_id": assessment_id,
                    "assignment_id": row["assignment_id"],
                    "snapshot_id": row["snapshot_id"],
                    "snapshot_sha256": row["snapshot_sha256"],
                    "status": row["status"],
                    "review_state": row["review_state"],
                    "review_version": row["review_version"],
                    "current_result_id": "d1000000-0000-4000-8000-000000000001",
                    "source_kind": row["source_kind"],
                    "presentation_evidence_class": (
                        "FABRICATED_FIXTURE" if fabricated else "UNVERIFIED_UPSTREAM_PROVENANCE"
                    ),
                    "evidence_is_trusted_upstream": bool(fabricated),
                    "evidence_basis": "synthetic_demo_fixture_descriptor",
                    "values_are_fabricated": fabricated,
                    "scientific_presentation": presentation_key,
                    # research_output == the pinned actual_integration.result_view,
                    # byte-for-byte in shape: flat, no nested "research_score"
                    # wrapper, shap.attributions as a name->value mapping with NO
                    # relative share (a derived science the dashboard must not make).
                    "research_output": _result_view(),
                    # One served envelope per language; the dashboard renders the
                    # chosen one verbatim and refetches nothing.
                    "explanations": {
                        "en": _presentation("en"),
                        "ar-EG": _presentation("ar-EG"),
                    },
                })
            if path == "/v1/me/documents":
                if self._require("patient") is None:
                    return
                items = [
                    {key: value for key, value in row.items() if key != "original_filename_sanitized"}
                    for row in state.documents.values()
                ]
                return self._send(200, {"contract_version": CONTRACT_VERSION, "items": items,
                                        "next_cursor": None})
            if path.startswith("/v1/me/documents/") and path.endswith("/content"):
                if self._require("patient") is None:
                    return
                document_id = path.split("/")[4]
                document = state.documents.get(document_id)
                if document is None:
                    return self._error(404, "document_not_found", "document not found")
                return self._send_bytes(200, b"%PDF-1.4 mock d5c document\n", "application/pdf")
            if path.startswith("/v1/me/documents/") and path.endswith("/extraction"):
                if self._require("patient") is None:
                    return
                document_id = path.split("/")[4]
                extraction = state.extractions.get(document_id)
                if extraction is None:
                    return self._error(404, "extraction_not_found", "no extraction")
                return self._send(200, extraction)
            if path.startswith("/v1/me/documents/"):
                if self._require("patient") is None:
                    return
                document_id = path.rsplit("/", 1)[-1]
                document = state.documents.get(document_id)
                if document is None:
                    return self._error(404, "document_not_found", "document not found")
                payload = dict(document)
                payload["original_filename_sanitized"] = "report.png"
                payload["latest_extraction"] = state.extractions.get(document_id)
                payload["event_count"] = 1
                return self._send(200, payload)
            if path == "/v1/me/notifications":
                if self._require("patient") is None:
                    return
                return self._send(200, {"contract_version": CONTRACT_VERSION,
                                        "items": [dict(row) for row in state.notifications],
                                        "next_cursor": None})
            if path == "/v1/me/messages":
                if self._require("patient") is None:
                    return
                return self._send(200, {"contract_version": CONTRACT_VERSION,
                                        "items": [dict(row) for row in state.messages],
                                        "next_cursor": None})
            if path == "/v1/me/history":
                if self._require("patient") is None:
                    return
                items = [
                    {"kind": "ASSESSMENT", "assessment_id": key, "status": row["status"],
                     "review_state": row["review_state"], "created_at": row["created_at"]}
                    for key, row in state.assessments.items()
                ]
                return self._send(200, {"contract_version": CONTRACT_VERSION, "items": items,
                                        "next_cursor": None})
            if path == "/v1/doctor/assignments/" + ASSIGNMENT_ID + "/history":
                if self._require("doctor") is None:
                    return
                items = [
                    {"kind": "REVIEW", "review_id": row["review_id"], "assessment_id": key,
                     "decision": row["decision"], "recorded_at": row["recorded_at"]}
                    for key, row in state.reviews.items()
                ]
                return self._send(200, {"contract_version": CONTRACT_VERSION, "items": items,
                                        "next_cursor": None})
            return self._error(404, "not_found", "not found")

        def do_POST(self):  # noqa: N802
            body = self._body()
            self._record("POST", body)
            path = self._path()
            if path == "/v1/auth/login":
                email = str(body.get("email") or "").strip().lower()
                account = ACCOUNTS.get(email)
                if account is None or body.get("password") != account["password"]:
                    return self._error(401, "authentication_failed", "invalid credentials")
                token = f"tok-{uuid.uuid4()}"
                state.sessions[token] = email
                return self._send(200, {
                    "contract_version": CONTRACT_VERSION,
                    "user_id": account["user_id"],
                    "role": account["role"],
                    "profile_id": account.get("profile_id"),
                    "session_token": token,
                    "expires_at": "2026-12-03T09:00:00Z",
                    "password_change_required": bool(account.get("password_change_required")),
                    "session_id": _new_id(),
                })
            if path == "/v1/auth/logout":
                actor = self._require()
                if actor is None:
                    return
                state.revoked.add(actor["token"])
                return self._send(200, {"contract_version": CONTRACT_VERSION,
                                        "revoked": True, "session_id": _new_id()})
            if path == "/v1/auth/refresh":
                if self._require() is None:
                    return
                return self._error(401, "invalid_session", "refresh is not exercised by the mock")
            if path == "/v1/me/password":
                actor = self._require()
                if actor is None:
                    return
                if body.get("current_password") != ACCOUNTS[actor["email"]]["password"]:
                    return self._error(422, "validation_failed", "the current password does not match")
                ACCOUNTS[actor["email"]]["password"] = str(body.get("new_password"))
                ACCOUNTS[actor["email"]]["password_change_required"] = False
                for token in list(state.sessions):
                    if token != actor["token"] and state.sessions[token] == actor["email"]:
                        state.revoked.add(token)
                return self._send(200, {
                    "contract_version": CONTRACT_VERSION,
                    "user_id": actor["user_id"],
                    "changed_at": "2026-12-02T09:30:00Z",
                    "revoked_other_sessions": 1,
                    "password_change_required": False,
                })
            if path == "/v1/patients/register":
                access_code = str(body.get("access_code") or "")
                if len(access_code) < 32 or not body.get("consent_ack"):
                    return self._error(422, "invalid_invitation", "invalid invitation")
                email = str(body.get("email") or "").lower()
                ACCOUNTS.setdefault(email, {
                    "password": str(body.get("password")),
                    "role": "patient",
                    "user_id": _new_id(),
                    "profile_id": PROFILE_ID,
                    "display_name": "Registered demo patient",
                })
                token = f"tok-{uuid.uuid4()}"
                state.sessions[token] = email
                return self._send(201, {
                    "contract_version": CONTRACT_VERSION,
                    "user_id": ACCOUNTS[email]["user_id"],
                    "patient_id": PATIENT_ID,
                    "assignment_id": ASSIGNMENT_ID,
                    "session_id": _new_id(),
                    "session_token": token,
                    "expires_at": "2026-12-03T09:00:00Z",
                    "subject_label": "DEMO-SUBJECT-4F2A91C7",
                })
            if path == "/v1/patients/link":
                if self._require("doctor") is None:
                    return
                if not body.get("accept_linking"):
                    return self._error(422, "validation_failed", "linking must be accepted")
                return self._send(200, {"contract_version": CONTRACT_VERSION,
                                        "assignment_id": _new_id(), "linked": True})
            if path == "/v1/admin/doctors":
                if self._require("admin") is None:
                    return
                email = str(body.get("email") or "")
                if not email.endswith("@cardioassist.local"):
                    return self._error(422, "invalid_demo_identifier", "synthetic domain only")
                return self._send(201, {
                    "contract_version": CONTRACT_VERSION,
                    "doctor_id": _new_id(),
                    "user_id": _new_id(),
                    "role": "doctor",
                    "temp_secret": "ONE-TIME-TEMP-SECRET-NOT-STORED",
                    "display_name": str(body.get("display_name") or ""),
                })
            if path == "/v1/doctor/verified-visits":
                if self._require("doctor") is None:
                    return
                if body.get("attestation_code") not in ATTESTATIONS:
                    return self._error(422, "invalid_attestation", "unknown attestation")
                return self._send(201, {
                    "contract_version": CONTRACT_VERSION,
                    "visit_id": _new_id(),
                    "visit_ref": str(body.get("visit_ref")),
                    "subject_label": "DEMO-SUBJECT-4F2A91C7",
                    "attested_at": "2026-12-02T09:00:00Z",
                })
            if path.endswith("/invitations"):
                if self._require("doctor") is None:
                    return
                visit_id = path.split("/")[4]
                return self._send(201, {
                    "contract_version": CONTRACT_VERSION,
                    "invitation_id": _new_id(),
                    "access_code": "DEMO-INVITATION-CODE-0000000000000001",
                    "expires_at": "2026-12-03T09:00:00Z",
                    "visit_id": visit_id,
                    "status": "ACTIVE",
                    "issued_at": "2026-12-02T09:00:00Z",
                    "attempt_count": 0,
                    "max_attempts": 5,
                    "consumed_at": None,
                    "revoked_at": None,
                })
            if path == "/v1/assessments":
                if self._require("patient") is None:
                    return
                if body.get("input_mode") == "ocr_confirmed":
                    # Authorization before payload shape: the refusal leaks nothing.
                    return self._error(403, "ocr_inference_not_authorized",
                                       "OCR-confirmed inference is not authorized")
                if body.get("contract_version") != CONTRACT_VERSION:
                    return self._error(400, "malformed_request", "contract_version")
                panel = body.get("panel_input") or {}
                if set(panel) != {"inputs", "units", "missing_reasons"}:
                    return self._error(422, "malformed_request", "panel_input")
                assessment_id = _new_id()
                state.assessments[assessment_id] = {
                    "contract_version": CONTRACT_VERSION,
                    "assessment_id": assessment_id,
                    "assignment_id": str(body.get("assignment_id")),
                    "health_profile_id": str(body.get("health_profile_id")),
                    "snapshot_id": _new_id(),
                    "snapshot_sha256": "c" * 64,
                    "panel_id": PANEL_ID,
                    "panel_version": PANEL_VERSION,
                    "source_contract_version": "term1.c2.intake/v1",
                    "status": "INFERENCE_RUNNING",
                    "reason_code": None,
                    "review_state": "NOT_REVIEWED",
                    "review_version": 0,
                    "source_kind": "synthetic_demo_patient_manual",
                    "research_output": None,
                    "inputs": panel.get("inputs"),
                    "units": panel.get("units"),
                    "missing_reasons": panel.get("missing_reasons"),
                    "created_at": "2026-12-02T09:10:00Z",
                }
                return self._send(201, dict(state.assessments[assessment_id]))
            if path.endswith("/reviews"):
                if self._require("doctor") is None:
                    return
                assessment_id = path.split("/")[3]
                row = state.assessments.get(assessment_id)
                if row is None:
                    return self._error(404, "assessment_not_found", "assessment not found")
                decision = body.get("decision")
                if decision not in REASON_CODES or body.get("reason_code") not in REASON_CODES[decision]:
                    return self._error(422, "validation_failed", "reason_code")
                if body.get("expected_review_version") != row["review_version"] or \
                        body.get("expected_review_state") != row["review_state"]:
                    return self._error(409, "review_conflict", "the review changed first")
                with state.lock:
                    state.review_requests += 1
                review = {
                    "review_id": _new_id(),
                    "assessment_id": assessment_id,
                    "decision": decision,
                    "recorded_at": "2026-12-02T09:20:00Z",
                }
                state.reviews[assessment_id] = review
                row["review_state"] = decision
                row["review_version"] = 1
                return self._send(201, {
                    "contract_version": CONTRACT_VERSION,
                    "review_id": review["review_id"],
                    "assessment_id": assessment_id,
                    "decision": decision,
                    "reason_code": body.get("reason_code"),
                    "effective_state": decision,
                    "review_version": 1,
                    "status": row["status"],
                    "recorded_at": review["recorded_at"],
                })
            if path.endswith("/follow-up"):
                if self._require("doctor") is None:
                    return
                if body.get("review_id") is None or not str(body.get("note") or "").strip():
                    return self._error(422, "validation_failed", "note")
                prescription = body.get("prescription_json")
                if prescription is not None:
                    if prescription.get("kind") != "EDUCATIONAL_DEMO" or \
                            any(item not in EDUCATIONAL_ITEMS for item in prescription.get("items", [])):
                        return self._error(422, "validation_failed", "prescription_json")
                with state.lock:
                    state.follow_up_requests += 1
                message_id = _new_id()
                notification_id = _new_id()
                state.messages.append({
                    "message_id": message_id,
                    "assessment_id": path.split("/")[3],
                    "review_id": str(body.get("review_id")),
                    "body": str(body.get("note")),
                    "prescription_json": prescription,
                    "created_at": "2026-12-02T09:25:00Z",
                    "notification_id": notification_id,
                    "delivery_state": "PENDING",
                    "notification_version": 0,
                    "read_at": None,
                })
                state.notifications.append({
                    "notification_id": notification_id,
                    "type": "follow_up_available",
                    "message_id": message_id,
                    "delivery_state": "PENDING",
                    "version": 0,
                    "created_at": "2026-12-02T09:25:00Z",
                    "read_at": None,
                })
                return self._send(201, {
                    "contract_version": CONTRACT_VERSION,
                    "message_id": message_id,
                    "notification_id": notification_id,
                    "assessment_id": path.split("/")[3],
                    "review_id": str(body.get("review_id")),
                    "created_at": "2026-12-02T09:25:00Z",
                })
            if path.endswith("/read"):
                if self._require("patient") is None:
                    return
                notification_id = path.split("/")[4]
                row = next((item for item in state.notifications if item["notification_id"] == notification_id), None)
                if row is None:
                    return self._error(404, "notification_not_found", "not found")
                if body.get("expected_version") != row["version"]:
                    return self._error(409, "version_conflict", "the notification changed first")
                row["delivery_state"] = "READ"
                row["version"] = int(row["version"]) + 1
                row["read_at"] = "2026-12-02T09:26:00Z"
                return self._send(200, {
                    "contract_version": CONTRACT_VERSION,
                    "notification_id": notification_id,
                    "delivery_state": "READ",
                    "version": row["version"],
                    "read_at": row["read_at"],
                })
            if path == "/v1/me/documents":
                if self._require("patient") is None:
                    return
                document_id = _new_id()
                media = "image/png"
                content_type = self.headers.get("Content-Type", "")
                if "application/pdf" in content_type:
                    media = "application/pdf"
                kind = "RESTING_CARDIAC_DEMO_REPORT"
                template = DOCUMENT_TEMPLATES[kind]
                state.documents[document_id] = {
                    "contract_version": CONTRACT_VERSION,
                    "document_id": document_id,
                    "status": "STORED",
                    "document_kind": kind,
                    "fixture_template_id": template,
                    "declared_media_type": media,
                    "byte_size": len(str(body)),
                    "page_count": 1,
                    "content_sha256": hashlib.sha256(str(body).encode()).hexdigest(),
                    "pixel_width": 1654,
                    "pixel_height": 2339,
                    "created_at": "2026-12-02T09:02:00Z",
                    "latest_extraction_status": None,
                }
                return self._send(201, dict(state.documents[document_id]))
            if path.endswith("/extract"):
                if self._require("patient") is None:
                    return
                document_id = path.split("/")[4]
                if document_id not in state.documents:
                    return self._error(404, "document_not_found", "document not found")
                status = "EXTRACTED_DRAFT" if state.ocr_template_supported else "UNSUPPORTED_TEMPLATE"
                extraction = {
                    "contract_version": CONTRACT_VERSION,
                    "document_id": document_id,
                    "extraction_id": EXTRACTION_ID,
                    "extraction_version": 1,
                    "extraction_status": status,
                    "template_id": DOCUMENT_TEMPLATES["RESTING_CARDIAC_DEMO_REPORT"],
                    "is_confirmed": False,
                    "confirmed_values_sha256": None,
                    "fields": [
                        {"field_name": "age", "raw_text": "58 years", "typed_value_json": 58,
                         "confirmed_value_json": None, "unit": "years", "confirmed_unit": None,
                         "missing_reason": None, "confidence": 0.99, "conflict_flag": False,
                         "parse_status": "PARSED", "provenance_kind": "OCR_EXTRACTED_UNCONFIRMED"},
                        {"field_name": "sex", "raw_text": "Male", "typed_value_json": 1,
                         "confirmed_value_json": None, "unit": None, "confirmed_unit": None,
                         "missing_reason": None, "confidence": 0.95, "conflict_flag": False,
                         "parse_status": "PARSED", "provenance_kind": "OCR_EXTRACTED_UNCONFIRMED"},
                        {"field_name": "cp", "raw_text": "Atypical angina", "typed_value_json": 3,
                         "confirmed_value_json": None, "unit": None, "confirmed_unit": None,
                         "missing_reason": None, "confidence": 0.9, "conflict_flag": False,
                         "parse_status": "PARSED", "provenance_kind": "OCR_EXTRACTED_UNCONFIRMED"},
                        {"field_name": "trestbps", "raw_text": "not recorded", "typed_value_json": None,
                         "confirmed_value_json": None, "unit": None, "confirmed_unit": None,
                         "missing_reason": "not_measured", "confidence": None, "conflict_flag": False,
                         "parse_status": "MISSING", "provenance_kind": "OCR_EXTRACTED_UNCONFIRMED"},
                        {"field_name": "restecg", "raw_text": "not recorded", "typed_value_json": None,
                         "confirmed_value_json": None, "unit": None, "confirmed_unit": None,
                         "missing_reason": "not_measured", "confidence": None, "conflict_flag": False,
                         "parse_status": "MISSING", "provenance_kind": "OCR_EXTRACTED_UNCONFIRMED"},
                    ],
                    "created_at": "2026-12-02T09:03:00Z",
                }
                state.extractions[document_id] = extraction
                state.documents[document_id]["latest_extraction_status"] = status
                state.documents[document_id]["latest_extraction_id"] = EXTRACTION_ID
                state.documents[document_id]["latest_extraction_version"] = 1
                return self._send(200, extraction)
            if path.endswith("/confirm"):
                if self._require("patient") is None:
                    return
                document_id = path.split("/")[4]
                required = {"contract_version", "extraction_id", "extraction_version",
                            "confirmed_inputs", "units", "missing_reasons",
                            "confirm_fabricated_demo_inputs"}
                if set(body) != required:
                    return self._error(400, "malformed_request", "exact DOC7 body required")
                extraction = state.extractions.get(document_id)
                if extraction is None:
                    return self._error(404, "extraction_not_found", "no extraction")
                extraction["is_confirmed"] = True
                extraction["extraction_status"] = "CONFIRMED_BY_PATIENT"
                digest = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
                extraction["confirmed_values_sha256"] = digest
                for field in extraction["fields"]:
                    value = (body.get("confirmed_inputs") or {}).get(field["field_name"])
                    if value is not None:
                        field["confirmed_value_json"] = value
                        field["confirmed_unit"] = (body.get("units") or {}).get(field["field_name"])
                        field["provenance_kind"] = "OCR_EXTRACTED_PATIENT_CONFIRMED"
                return self._send(200, {
                    "contract_version": CONTRACT_VERSION,
                    "document_id": document_id,
                    "extraction_id": EXTRACTION_ID,
                    "extraction_version": 1,
                    "is_confirmed": True,
                    "confirmed_values_sha256": digest,
                    "event_type": "PATIENT_CONFIRMED",
                    "confirmed_at": "2026-12-02T09:04:00Z",
                })
            return self._error(404, "not_found", "not found")

        def do_PATCH(self):  # noqa: N802
            body = self._body()
            self._record("PATCH", body)
            if self._path() != "/v1/me/health-profile":
                return self._error(404, "not_found", "not found")
            if self._require("patient") is None:
                return
            required = {"contract_version", "panel_id", "panel_version", "inputs", "units", "missing_reasons"}
            if not required.issubset(set(body)):
                return self._error(400, "malformed_request", "missing members")
            if body.get("expected_version_number") not in (None, 2):
                return self._error(409, "profile_version_conflict", "a newer profile exists")
            inputs = body.get("inputs") or {}
            if not all(inputs.get(field) is not None for field in ("age", "sex", "cp")):
                return self._error(422, "invalid_panel_input", "mandatory fields missing")
            return self._send(200, {
                "contract_version": CONTRACT_VERSION,
                "health_profile_id": PROFILE_ID,
                "version_number": 3,
                "status": "COMPLETE",
                "panel_id": PANEL_ID,
                "panel_version": PANEL_VERSION,
                "schema_version": "term1.c2.profile/v1",
                "inputs": inputs,
                "units": body.get("units") or {},
                "missing_reasons": body.get("missing_reasons") or {},
                "provenance": {"source_contract_version": "term1.c2.intake/v1",
                               "source_kind": "synthetic_demo_patient_manual"},
                "profile_sha256": "d" * 64,
                "created_at": "2026-12-02T09:30:00Z",
            })

    return Handler


class MockServer:
    """Context manager around a threaded HTTP server bound to a free port."""

    def __init__(self) -> None:
        self.state = MockState()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _handler_factory(self.state))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def __enter__(self) -> "MockServer":
        self.thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)


def main() -> None:  # pragma: no cover - operator entry point
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--withheld", action="store_true",
                        help="serve WITHHELD_NO_RESULT so the withholding screen can be seen")
    parser.add_argument("--unverified", action="store_true",
                        help="serve values_are_fabricated=null / WITHHELD_UNVERIFIED")
    parser.add_argument(
        "--patient-science",
        default="pending",
        choices=("pending", "status_only", "r2", "malformed", "not_object",
                 "unknown_schema_version", "schema_invalid", "forbidden", "error"),
        help="answer for GET /v1/me/assessments/{id}/scientific-read "
             "(default: pending — the pinned inventory serves no such route)",
    )
    args = parser.parse_args()
    state = MockState()
    state.seed_ready_assessment()
    state.patient_science_mode = args.patient_science
    state.scientific_withheld = bool(args.withheld)
    if args.unverified:
        state.scientific_tristate = True
        state.scientific_fabricated = None
    server = ThreadingHTTPServer((args.host, args.port), _handler_factory(state))
    print(f"mock D5-C listening on http://{args.host}:{args.port}")
    print("accounts: " + ", ".join(f"{email}" for email in ACCOUNTS))
    print(f"patient scientific read: {state.patient_science_mode}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:  # pragma: no cover
        server.server_close()


if __name__ == "__main__":  # pragma: no cover
    main()
