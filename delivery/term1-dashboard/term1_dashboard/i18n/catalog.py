"""Centralised UI message catalog for the Term 1 dashboard.

Two catalogues exist and they must never be merged:

``IBEE``
    ``data/ibee/message_catalog.json`` + ``knowledge_base.json`` -- the pinned,
    scientifically reviewed message set. Every scientific sentence, feature
    label, codebook label and limitation shown in the app comes from there.

``UI`` (this module)
    Navigation, buttons, form hints, validation messages, empty states and the
    demonstration banners. Nothing here states a scientific fact, a score, a
    threshold or a diagnosis, and nothing here is a translation of IBEE text.

Selecting a language therefore re-renders chrome only; every scientific value
is re-read from the same pinned payload and is never translated by the UI.
"""

from __future__ import annotations

from typing import Final

LANGUAGES: Final[tuple[str, ...]] = ("ar-EG", "en")
DEFAULT_LANGUAGE: Final[str] = "en"
LANGUAGE_LABELS: Final[dict[str, str]] = {"en": "English", "ar-EG": "العربية (مصري)"}
DIRECTION_BY_LANGUAGE: Final[dict[str, str]] = {"en": "ltr", "ar-EG": "rtl"}

UI_CATALOG_VERSION: Final[str] = "cardioassist.term1.dashboard.ui_messages/v1"
UI_CATALOG_REVIEW_STATUS: Final[str] = "PROTOTYPE_COPY_PENDING_CLINICAL_CONTENT_REVIEW"

# Every entry: key -> {"en": ..., "ar-EG": ...}
# Arabic is written as Egyptian colloquial product copy, not a literal gloss of
# the English string. Technical identifiers (SHAP, LIME, PENDING_REVIEW, keys,
# contract versions, feature ids) stay in Latin script inside both languages.
MESSAGES: Final[dict[str, dict[str, str]]] = {
    # ---------------------------------------------------------------- shell
    "app.title": {
        "en": "CardioAssist AI — Term 1 research dashboard",
        "ar-EG": "CardioAssist AI — لوحة أبحاث المرحلة الأولى",
    },
    "app.tagline": {
        "en": "Patient and doctor experience, prepared from pinned IBEE fixtures.",
        "ar-EG": "تجربة المريض والطبيب، متجهزة من نسخ IBEE المثبتة.",
    },
    "app.demo_banner": {
        "en": "DEMONSTRATION BUILD — synthetic fixtures only. No live backend, no model execution, no real patient data. Nothing here is a diagnosis or clinical advice.",
        "ar-EG": "نسخة تجريبية للعرض — بيانات صناعية بس. مفيش سيرفر شغال، ومفيش تشغيل للنموذج، ومفيش بيانات مرضى حقيقية. اللي هنا مش تشخيص ولا نصيحة إكلينيكية.",
    },
    "app.mode_label": {
        "en": "Viewing as",
        "ar-EG": "بتشوف باسم",
    },
    "app.language_label": {"en": "Language", "ar-EG": "اللغة"},
    "app.direction_label": {"en": "Layout direction", "ar-EG": "اتجاه الصفحة"},
    "app.role_patient": {"en": "Patient", "ar-EG": "مريض"},
    "app.role_doctor": {"en": "Doctor", "ar-EG": "طبيب"},
    "app.role_design": {"en": "Design reference", "ar-EG": "مرجع تصميم"},
    "app.role_evidence": {"en": "Reviewer evidence", "ar-EG": "أدلة للمراجع"},
    "app.sidebar_nav": {"en": "Screens", "ar-EG": "الشاشات"},
    "app.sidebar_language": {"en": "Language & layout", "ar-EG": "اللغة والاتجاه"},
    "app.footer": {
        "en": "Research prototype. Not approved for clinical diagnosis, triage, treatment or patient self-assessment.",
        "ar-EG": "نموذج بحثي. مش معتمد للتشخيص أو الفرز أو العلاج أو التقييم الذاتي للمريض.",
    },
    "app.language_switch_note": {
        "en": "Switching language re-renders the same pinned payload. It runs no inference and changes no scientific value.",
        "ar-EG": "تغيير اللغة بيعيد عرض نفس البيانات المثبتة. مفيش تشغيل للنموذج ولا تغيير في أي قيمة علمية.",
    },
    "app.simulated_tag": {"en": "SIMULATED", "ar-EG": "محاكاة"},
    "app.synthetic_tag": {"en": "SYNTHETIC", "ar-EG": "صناعي"},
    "app.read_only_tag": {"en": "READ-ONLY", "ar-EG": "قراءة فقط"},

    # ---------------------------------------------------------------- shared
    "common.back": {"en": "Back", "ar-EG": "رجوع"},
    "common.next": {"en": "Continue", "ar-EG": "كمل"},
    "common.cancel": {"en": "Cancel", "ar-EG": "إلغاء"},
    "common.close": {"en": "Close", "ar-EG": "إغلاق"},
    "common.save": {"en": "Save", "ar-EG": "حفظ"},
    "common.edit": {"en": "Edit", "ar-EG": "تعديل"},
    "common.confirm": {"en": "Confirm", "ar-EG": "تأكيد"},
    "common.optional": {"en": "optional", "ar-EG": "اختياري"},
    "common.required": {"en": "required", "ar-EG": "مطلوب"},
    "common.missing": {"en": "not provided", "ar-EG": "مش متسجل"},
    "common.none": {"en": "None", "ar-EG": "مفيش"},
    "common.empty": {"en": "Nothing here yet.", "ar-EG": "لسه مفيش حاجة هنا."},
    "common.show_details": {"en": "Show details", "ar-EG": "اعرض التفاصيل"},
    "common.value": {"en": "Value", "ar-EG": "القيمة"},
    "common.unit": {"en": "Unit", "ar-EG": "الوحدة"},
    "common.code": {"en": "Code", "ar-EG": "الكود"},
    "common.status": {"en": "Status", "ar-EG": "الحالة"},
    "common.date": {"en": "Date", "ar-EG": "التاريخ"},
    "common.reference": {"en": "Reference", "ar-EG": "المرجع"},
    "common.source": {"en": "Source", "ar-EG": "المصدر"},
    "common.version": {"en": "Version", "ar-EG": "الإصدار"},
    "common.not_available": {"en": "Not available", "ar-EG": "مش متاح"},
    "common.unavailable_state": {"en": "Unavailable in this build", "ar-EG": "مش متاح في النسخة دي"},
    "common.loading": {"en": "Working…", "ar-EG": "بيشتغل…"},
    "common.simulated_action": {
        "en": "This interaction is simulated in the prototype; it writes nothing.",
        "ar-EG": "التفاعل ده محاكاة في النموذج؛ ومش بيكتب أي حاجة.",
    },
    "common.requires_backend": {
        "en": "Requires a live backend in a later, separately authorized integration.",
        "ar-EG": "محتاج سيرفر شغال في تكامل لاحق ومصرح بيه لوحده.",
    },

    # ---------------------------------------------------------------- patient auth
    "patient.auth.title": {
        "en": "Sign in or enrol",
        "ar-EG": "تسجيل الدخول أو التسجيل",
    },
    "patient.auth.lead": {
        "en": "The prototype shows the enrolment path without contacting any server. Fields are illustrative; nothing is stored.",
        "ar-EG": "النموذج بيوضح مسار التسجيل من غير ما يتصل بأي سيرفر. الخانات للتوضيح بس، ومفيش أي حاجة بتتخزن.",
    },
    "patient.auth.tab_signin": {"en": "Sign in", "ar-EG": "دخول"},
    "patient.auth.tab_register": {"en": "Register with access code", "ar-EG": "تسجيل بكود دخول"},
    "patient.auth.tab_assignment": {"en": "Assigned doctor", "ar-EG": "الطبيب المسؤول"},
    "patient.auth.email": {"en": "Email", "ar-EG": "البريد الإلكتروني"},
    "patient.auth.password": {"en": "Password", "ar-EG": "كلمة السر"},
    "patient.auth.access_code": {"en": "Access code", "ar-EG": "كود الدخول"},
    "patient.auth.access_code_help": {
        "en": "A single-use code issued by a doctor after a verified in-person visit. The real code is at least 32 characters.",
        "ar-EG": "كود بيستخدم مرة واحدة، بيصدره الطبيب بعد زيارة موثقة. الكود الحقيقي 32 حرف على الأقل.",
    },
    "patient.auth.identifier": {"en": "Demo identifier", "ar-EG": "معرّف تجريبي"},
    "patient.auth.identifier_help": {
        "en": "Synthetic demo identifier only, in the form DEMO-SUBJECT-XXXXXXXX.",
        "ar-EG": "معرّف صناعي للتجربة بس، بالشكل DEMO-SUBJECT-XXXXXXXX.",
    },
    "patient.auth.consent": {
        "en": "I understand this is a synthetic demonstration and not clinical care.",
        "ar-EG": "فاهم إن ده عرض صناعي ومش رعاية إكلينيكية.",
    },
    "patient.auth.submit_signin": {"en": "Sign in (simulated)", "ar-EG": "دخول (محاكاة)"},
    "patient.auth.submit_register": {"en": "Create account (simulated)", "ar-EG": "إنشاء حساب (محاكاة)"},
    "patient.auth.synthetic_label": {
        "en": "Synthetic demonstration account — no real identity is created.",
        "ar-EG": "حساب تجريبي صناعي — مفيش هوية حقيقية بتتعمل.",
    },
    "patient.auth.assigned_doctor": {"en": "Assigned doctor", "ar-EG": "الطبيب المسؤول"},
    "patient.auth.assigned_doctor_demo": {"en": "Dr. Demo Physician", "ar-EG": "د. طبيب تجريبي"},
    "patient.auth.assignment_note": {
        "en": "Assignments are created from a doctor's single-use invitation; a patient cannot self-assign to a doctor.",
        "ar-EG": "الربط بيتم من دعوة بيصدرها الطبيب وتتستخدم مرة واحدة؛ المريض مايقدرش يربط نفسه بطبيب.",
    },
    "patient.auth.validation_email": {
        "en": "Enter an email address in the demo form.",
        "ar-EG": "اكتب بريد إلكتروني في نموذج التجربة.",
    },
    "patient.auth.validation_code": {
        "en": "The access code is shorter than the 32-character minimum the contract requires.",
        "ar-EG": "كود الدخول أقصر من الحد الأدنى 32 حرف اللي العقد بيطلبه.",
    },
    "patient.auth.validation_consent": {
        "en": "Tick the synthetic-demonstration acknowledgement to continue.",
        "ar-EG": "علّم على إقرار العرض الصناعي عشان تكمل.",
    },

    # ---------------------------------------------------------------- patient dashboard
    "patient.nav.overview": {"en": "Overview", "ar-EG": "نظرة عامة"},
    "patient.nav.new_assessment": {"en": "New assessment", "ar-EG": "تقييم جديد"},
    "patient.nav.assessments": {"en": "Previous assessments", "ar-EG": "التقييمات السابقة"},
    "patient.nav.documents": {"en": "Reports & documents", "ar-EG": "التقارير والمستندات"},
    "patient.nav.review": {"en": "Doctor review status", "ar-EG": "حالة مراجعة الطبيب"},
    "patient.nav.messages": {"en": "Notifications & messages", "ar-EG": "الإشعارات والرسايل"},
    "patient.nav.history": {"en": "History", "ar-EG": "السجل"},
    "patient.dashboard.greeting": {"en": "Your assessments", "ar-EG": "التقييمات بتاعتك"},
    "patient.dashboard.status_card": {"en": "Current status", "ar-EG": "الحالة الحالية"},
    "patient.dashboard.status_only_tag": {"en": "STATUS ONLY", "ar-EG": "الحالة فقط"},
    "patient.dashboard.fixture_tag": {"en": "SYNTHETIC DEMONSTRATION", "ar-EG": "عرض صناعي"},
    "common.active": {"en": "Active", "ar-EG": "نشط"},
    "common.original_language": {"en": "original language", "ar-EG": "اللغة الأصلية"},
    "common.tag_simulated_yes": {"en": "yes", "ar-EG": "أيوه"},
    "patient.panel.code": {"en": "Code", "ar-EG": "الكود"},
    "doctor.dashboard.patient_label": {"en": "Patient label", "ar-EG": "تصنيف المريض"},
    "doctor.dashboard.demo_subject": {"en": "DEMO SUBJECT", "ar-EG": "مريض تجريبي"},
    "doctor.assessment.fabricated_stamp": {"en": "DEMO — FABRICATED", "ar-EG": "تجريبي — مصطنع"},
    "doctor.assessment.report_footer": {
        "en": "Rendered from fixture data; no stored bytes are read in this build.",
        "ar-EG": "معروض من بيانات تجريبية؛ ومفيش بايتات مخزنة بتتقري في النسخة دي.",
    },
    "doctor.assessment.report_no_content": {
        "en": "— no extracted content for this demonstration document —",
        "ar-EG": "— مفيش محتوى مستخرج للمستند التجريبي ده —",
    },
    "doctor.assessment.report_not_recorded": {"en": "not recorded", "ar-EG": "مش مسجل"},
    "doctor.assessment.ocr_document_line": {"en": "SYNTHETIC DEMONSTRATION DOCUMENT", "ar-EG": "مستند عرض صناعي"},
    "patient.dashboard.next_step": {"en": "What happens next", "ar-EG": "الخطوة الجاية"},
    "patient.dashboard.no_score_notice": {
        "en": "The patient view is status-only in this checkpoint. No score, no attribution and no raw model value is shown here by design.",
        "ar-EG": "شاشة المريض بتعرض الحالة بس في المرحلة دي. مفيش درجة ولا تفسير ولا قيمة خام للنموذج بتظهر هنا، وده مقصود.",
    },
    "patient.dashboard.start_new": {"en": "Start a new assessment", "ar-EG": "ابدأ تقييم جديد"},
    "patient.dashboard.open_latest": {"en": "Open latest assessment", "ar-EG": "افتح آخر تقييم"},
    "patient.dashboard.count_assessments": {"en": "Assessments recorded", "ar-EG": "تقييمات متسجلة"},
    "patient.dashboard.count_documents": {"en": "Documents in the demo", "ar-EG": "مستندات في التجربة"},
    "patient.dashboard.pending_review": {"en": "Awaiting doctor review", "ar-EG": "مستنية مراجعة الطبيب"},
    "patient.dashboard.next_step_pending": {
        "en": "Your assessment is waiting for a doctor to review it. Waiting is not acceptance.",
        "ar-EG": "التقييم بتاعك مستني الطبيب يراجعه. الاستنيا مش معناه إنه اتقبل.",
    },
    "patient.dashboard.next_step_validated": {
        "en": "The inputs passed validation. Run the (simulated) assessment to see the next state.",
        "ar-EG": "المدخلات عدت التحقق. شغّل التقييم (محاكاة) عشان تشوف الحالة اللي بعدها.",
    },
    "patient.dashboard.next_step_unavailable": {
        "en": "No scientific result is available for this assessment. Nothing is substituted.",
        "ar-EG": "مفيش نتيجة علمية متاحة للتقييم ده. ومفيش أي حاجة بتتعوض.",
    },
    "patient.dashboard.next_step_abstained": {
        "en": "A required optional value was missing, so the scientific path abstained. Supply the value to be reassessed.",
        "ar-EG": "قيمة اختيارية مطلوبة كانت ناقصة، فالمسار العلمي امتنع. سجّل القيمة عشان يتعمل تقييم جديد.",
    },
    "patient.dashboard.next_step_error": {
        "en": "The scientific result could not be validated safely. Nothing is shown and nothing is guessed.",
        "ar-EG": "النتيجة العلمية مااتحقتش بأمان. مفيش حاجة بتتعرض ومفيش تخمين.",
    },
    "patient.dashboard.review_acceptance_note": {
        "en": "An accepted review is a doctor's recorded decision inside the educational workflow. It is not a diagnosis and does not authorize clinical use.",
        "ar-EG": "المراجعة المقبولة هي قرار مسجل من الطبيب داخل مسار تعليمي. مش تشخيص، ومش تصريح باستخدام إكلينيكي.",
    },

    # ---------------------------------------------------------------- patient panel
    "patient.panel.title": {"en": "Five-field panel", "ar-EG": "لوحة الخمس خانات"},
    "patient.panel.lead": {
        "en": "Enter exactly these five fields. The panel is frozen: no extra field, no substituted value and no inferred symptom or ECG diagnosis.",
        "ar-EG": "سجّل الخمس خانات دي بالظبط. اللوحة مثبتة: مفيش خانة زيادة، ومفيش قيمة بتتعوض، ومفيش استنتاج لأعراض أو تشخيص من رسم القلب.",
    },
    "patient.panel.panel_id": {"en": "Panel", "ar-EG": "اللوحة"},
    "patient.panel.units_note": {
        "en": "Units come from the frozen panel contract; they cannot be edited.",
        "ar-EG": "الوحدات جاية من عقد اللوحة المثبت؛ ماينفعش تتعدل.",
    },
    "patient.panel.field_hint_numeric": {
        "en": "A whole number greater than zero.",
        "ar-EG": "رقم صحيح أكبر من صفر.",
    },
    "patient.panel.field_hint_code": {
        "en": "Choose one registered source code. The codebook is shown exactly as the contract defines it.",
        "ar-EG": "اختار كود من الأكواد المسجلة. الكود ببيتعرض زي ما العقد معرّفه بالظبط.",
    },
    "patient.panel.no_meaning_note": {
        "en": "IBEE-R1 now names the recorded source categories. What the dashboard still adds is nothing: each field shows the pinned label plus the declared meaning status and source, and no clinical gloss beyond them.",
        "ar-EG": "IBEE-R1 بقى بيسمّي فئات المصدر المسجلة. اللي اللوحة لسه مابضيفهوش حاجة: كل خانة بتعرض الاسم المثبت مع حالة المعنى والأساس المعلن، ومن غير أي تفسير إكلينيكي زيادة.",
    },
    "patient.panel.missing_choice": {"en": "No value — record why", "ar-EG": "مفيش قيمة — سجّل السبب"},
    "patient.panel.missing_reason": {"en": "Reason the value is missing", "ar-EG": "سبب غياب القيمة"},
    "patient.panel.missing_reason_not_measured": {"en": "Not measured", "ar-EG": "مااتقاسش"},
    "patient.panel.missing_reason_not_available": {"en": "Not available at the time", "ar-EG": "ماكانش متاح وقتها"},
    "patient.panel.missing_reason_unknown": {"en": "Unknown", "ar-EG": "مش معروف"},
    "patient.panel.missing_reason_not_provided": {"en": "Not provided", "ar-EG": "مااتقدمش"},
    "patient.panel.optional_note": {
        "en": "Only two of the five fields may legitimately be absent; the other three are required. A missing optional value makes the scientific path abstain instead of imputing.",
        "ar-EG": "خانتين بس من الخمسة ممكن يكونوا ناقصين بشكل مشروع؛ والتلاتة التانية مطلوبة. غياب قيمة اختيارية بيخلي المسار العلمي يمتنع بدل ما يكمّلها بتخمين.",
    },
    "patient.panel.submit": {"en": "Validate inputs", "ar-EG": "تحقق من المدخلات"},
    "patient.panel.validation_ok": {
        "en": "Inputs passed local shape validation. Nothing was sent anywhere.",
        "ar-EG": "المدخلات عدت التحقق المحلي. مفيش حاجة اتبعتت لأي مكان.",
    },
    "patient.panel.validation_error_numeric": {
        "en": "This field needs a positive whole number.",
        "ar-EG": "الخانة دي محتاجة رقم صحيح موجب.",
    },
    "patient.panel.validation_error_code": {
        "en": "Choose one of the registered codes.",
        "ar-EG": "اختار واحد من الأكواد المسجلة.",
    },
    "patient.panel.validation_error_required": {
        "en": "This field is required and cannot be left empty.",
        "ar-EG": "الخانة دي مطلوبة وماينفعش تفضل فاضية.",
    },
    "patient.panel.validation_error_reason": {
        "en": "Record why the value is missing; an unexplained gap is not accepted.",
        "ar-EG": "سجّل سبب غياب القيمة؛ الفراغ من غير سبب مش مقبول.",
    },
    "patient.panel.substitution_blocked": {
        "en": "A missing value is never replaced with an average, a default or another field's value.",
        "ar-EG": "القيمة الناقصة مابتدعمش بمتوسط ولا بقيمة افتراضية ولا بقيمة خانة تانية.",
    },

    # ---------------------------------------------------------------- lifecycle
    "patient.lifecycle.title": {"en": "Assessment lifecycle", "ar-EG": "دورة حياة التقييم"},
    "patient.lifecycle.lead": {
        "en": "Every state below is reachable in the prototype by simulation. The scientific states are read from the pinned engine's own output.",
        "ar-EG": "كل الحالات دي ممكن توصلها في النموذج بالمحاكاة. الحالات العلمية بتتقرأ من مخرجات المحرك المثبت نفسه.",
    },
    "patient.lifecycle.step": {"en": "Step", "ar-EG": "خطوة"},
    "patient.lifecycle.run_inference": {"en": "Run assessment (simulated)", "ar-EG": "شغّل التقييم (محاكاة)"},
    "patient.lifecycle.run_inference_help": {
        "en": "No model runs. The prototype swaps in the pinned payload for the next state.",
        "ar-EG": "مفيش نموذج بيشتغل. النموذج بيبدل البيانات المثبتة للحالة اللي بعدها.",
    },
    "patient.lifecycle.reset": {"en": "Reset the demo", "ar-EG": "إعادة ضبط التجربة"},
    "patient.lifecycle.accepted_not_diagnosis": {
        "en": "Accepted means the doctor recorded a decision in the educational workflow. It is not a diagnosis and not a clinical authorization.",
        "ar-EG": "يعني الطبيب سجّل قرار في المسار التعليمي. ده مش تشخيص ومش تصريح إكلينيكي.",
    },
    "patient.lifecycle.pending_is_not_accepted": {
        "en": "PENDING_REVIEW is not an accepted assessment. Nothing here should be read as approval.",
        "ar-EG": "PENDING_REVIEW مش تقييم مقبول. اللي هنا ماينفعش يتفهم كموافقة.",
    },
    "patient.lifecycle.state_draft": {"en": "Draft", "ar-EG": "مسودة"},
    "patient.lifecycle.state_input_validated": {"en": "Inputs validated", "ar-EG": "المدخلات اتحققت"},
    "patient.lifecycle.state_inference_running": {"en": "Inference running", "ar-EG": "الاستدلال شغال"},
    "patient.lifecycle.state_pending_review": {"en": "Pending doctor review", "ar-EG": "مستني مراجعة الطبيب"},
    "patient.lifecycle.state_unavailable": {"en": "Inference unavailable", "ar-EG": "الاستدلال مش متاح"},
    "patient.lifecycle.state_abstained": {"en": "Abstained", "ar-EG": "امتنع"},
    "patient.lifecycle.state_error": {"en": "Error", "ar-EG": "خطأ"},
    "patient.lifecycle.state_accepted": {"en": "Review accepted", "ar-EG": "المراجعة اتقبلت"},
    "patient.lifecycle.state_rejected": {"en": "Review rejected", "ar-EG": "المراجعة اترفضت"},
    "patient.lifecycle.state_reassessment": {"en": "Reassessment requested", "ar-EG": "مطلوب تقييم جديد"},
    "patient.lifecycle.state_unknown": {"en": "State", "ar-EG": "حالة"},

    # ---------------------------------------------------------------- patient assessment detail
    "patient.assessment.title": {"en": "Assessment detail (status only)", "ar-EG": "تفاصيل التقييم (الحالة بس)"},
    "patient.assessment.binding": {"en": "Record binding", "ar-EG": "ربط السجل"},
    "patient.assessment.assessment_id": {"en": "Assessment", "ar-EG": "التقييم"},
    "patient.assessment.snapshot_id": {"en": "Input snapshot", "ar-EG": "نسخة المدخلات"},
    "patient.assessment.review_state": {"en": "Review state", "ar-EG": "حالة المراجعة"},
    "patient.assessment.review_version": {"en": "Review version", "ar-EG": "إصدار المراجعة"},
    "patient.assessment.source": {"en": "How the values arrived", "ar-EG": "إزاي القيم وصلت"},
    "patient.assessment.demo_rows_note": {
        "en": "These rows are fabricated demonstration records from data/demo_dashboard/demo_state.json. They are not the redacted patient presentation below, which carries no identifiers.",
        "ar-EG": "الصفوف دي سجلات عرض مصطنعة من data/demo_dashboard/demo_state.json. ومش هي نسخة المريض المحجوبة تحت، اللي مابتشيلش أي معرّفات.",
    },
    "patient.panel.meaning_status": {"en": "Declared meaning status", "ar-EG": "حالة المعنى المعلنة"},
    "patient.assessment.evidence_class": {"en": "Evidence class", "ar-EG": "تصنيف الدليل"},
    "patient.assessment.redacted": {
        "en": "withheld from the patient projection",
        "ar-EG": "محجوب من نسخة المريض",
    },
    "patient.assessment.binding_redacted_note": {
        "en": "IBEE-R1 redacts the patient binding on purpose: this status-only projection carries no assessment id, snapshot id or digest. The dashboard shows the redaction instead of reading them from another source.",
        "ar-EG": "IBEE-R1 بيحجب ربط سجل المريض بقصد: نسخة الحالة دي مابتشيلش رقم التقييم ولا رقم نسخة المدخلات ولا الـdigest. اللوحة بتعرض الحجب بدل ما تقرأهم من مصدر تاني.",
    },
    "patient.assessment.withheld_notice": {
        "en": "Scientific fields are intentionally absent from the patient projection: score, SHAP, LIME, raw model values and doctor-only metadata are all withheld.",
        "ar-EG": "الحقول العلمية غايبة بقصد من نسخة المريض: الدرجة وSHAP وLIME والقيم الخام وبيانات الطبيب كلها محجوبة.",
    },
    "patient.assessment.no_doctor_metadata": {
        "en": "Model identity, calibration and quality evidence are doctor-only and are not rendered in this role.",
        "ar-EG": "هوية النموذج والمعايرة وأدلة الجودة للطبيب بس، ومابتتعرضش في الدور ده.",
    },
    "patient.assessment.what_you_can_do": {"en": "What you can do now", "ar-EG": "تقدر تعمل إيه دلوقتي"},
    "patient.assessment.add_document": {"en": "Upload a demo report", "ar-EG": "ارفع تقرير تجريبي"},
    "patient.assessment.contact_note": {
        "en": "For anything urgent, contact a clinician directly. The prototype cannot triage.",
        "ar-EG": "لو في أي حاجة مستعجلة، كلم طبيب مباشرة. النموذج مايقدرش يعمل فرز.",
    },

    # ---------------------------------------------------------------- patient documents / OCR
    "patient.documents.title": {"en": "Reports & documents", "ar-EG": "التقارير والمستندات"},
    "patient.documents.lead": {
        "en": "The prototype ships fabricated demo documents. It never reads an uploaded file, and no OCR engine runs.",
        "ar-EG": "النموذج جايب مستندات تجريبية مصطنعة. مابيقراش أي ملف بترفعه، ومفيش محرك OCR بيشتغل.",
    },
    "patient.documents.demo_only": {
        "en": "DEMO DOCUMENT — generated for this prototype, containing fabricated values.",
        "ar-EG": "مستند تجريبي — متولّد للنموذج ده، وفيه قيم مصطنعة.",
    },
    "patient.documents.select": {"en": "Choose a demo report", "ar-EG": "اختار تقرير تجريبي"},
    "patient.documents.upload_label": {"en": "Upload (demo — the file is not read)", "ar-EG": "رفع (تجريبي — الملف مايتقريش)"},
    "patient.documents.upload_result": {
        "en": "Recorded a synthetic upload event. The bytes were not parsed, stored or transmitted.",
        "ar-EG": "اتسجل حدث رفع صناعي. البايتات مااتقريتش ولا اتخزنت ولا اتبعتت.",
    },
    "patient.documents.metadata": {"en": "Document metadata", "ar-EG": "بيانات المستند"},
    "patient.documents.kind": {"en": "Document kind", "ar-EG": "نوع المستند"},
    "patient.documents.template": {"en": "Fixture template", "ar-EG": "قالب التجربة"},
    "patient.documents.pages": {"en": "Pages", "ar-EG": "صفحات"},
    "patient.documents.extracted": {"en": "Extracted draft", "ar-EG": "مسودة الاستخراج"},
    "patient.documents.extraction_unavailable": {
        "en": "Extraction unavailable: the operator OCR worker is not part of this build. No values are guessed to fill the gap.",
        "ar-EG": "الاستخراج مش متاح: عامل OCR مش جزء من النسخة دي. ومفيش قيم بتتخمن عشان تكمّل الفراغ.",
    },
    "patient.documents.extraction_refused": {
        "en": "Extraction refused for this document type. The prototype shows the refusal instead of a partial draft.",
        "ar-EG": "الاستخراج مرفوض لنوع المستند ده. النموذج بيعرض الرفض بدل مسودة ناقصة.",
    },
    "patient.documents.field_provenance": {"en": "Where each value came from", "ar-EG": "كل قيمة جاية منين"},
    "patient.documents.quote_column": {"en": "Report line", "ar-EG": "السطر في التقرير"},
    "patient.documents.provenance_ocr": {"en": "Read from the demo report by the prototype's fixture", "ar-EG": "متقرية من التقرير التجريبي عن طريق بيانات النموذج"},
    "patient.documents.provenance_page": {"en": "Page {page}, line {line}", "ar-EG": "صفحة {page}، سطر {line}"},
    "patient.documents.provenance_manual": {"en": "Entered by the patient", "ar-EG": "اتكتبت بمعرفة المريض"},
    "patient.documents.edit_draft": {"en": "Correct the draft before confirming", "ar-EG": "صحّح المسودة قبل التأكيد"},
    "patient.documents.patient_confirmation": {"en": "Patient confirmation", "ar-EG": "تأكيد المريض"},
    "patient.documents.patient_confirmation_text": {
        "en": "Confirming means the patient checked that the draft matches the paper report. It is not clinician verification.",
        "ar-EG": "التأكيد معناه إن المريض راجع إن المسودة مطابقة للورقة. ده مش تحقق من طبيب.",
    },
    "patient.documents.clinician_verification": {"en": "Clinician verification", "ar-EG": "تحقق الطبيب"},
    "patient.documents.clinician_verification_text": {
        "en": "Not performed. A clinician has not verified these values, and the prototype cannot record that verification.",
        "ar-EG": "مااتعملش. مفيش طبيب راجع القيم دي، والنموذج مايقدرش يسجل التحقق ده.",
    },
    "patient.documents.confirm_simulated": {"en": "Confirm the draft (simulated)", "ar-EG": "أكد المسودة (محاكاة)"},
    "patient.documents.confirmed_banner": {
        "en": "Draft confirmed by the patient in the prototype. Still not clinician-verified.",
        "ar-EG": "المسودة اتأكدت من المريض في النموذج. ولسه مش متحققة من طبيب.",
    },
    "patient.documents.not_manual": {
        "en": "These values keep their OCR-confirmed provenance. They are never relabelled as manual entry.",
        "ar-EG": "القيم دي بتحتفظ بمصدرها كمؤكدة بعد OCR. مابتنقلبش أبدًا لمدخلات يدوية.",
    },
    "patient.documents.template_unsupported": {
        "en": "This template is not accepted for intake. The refusal is shown, not worked around.",
        "ar-EG": "القالب ده مش مقبول للاستقبال. الرفض بيظهر، ومش بنلتف حواليه.",
    },

    # ---------------------------------------------------------------- patient messages
    "patient.messages.title": {"en": "Notifications & messages", "ar-EG": "الإشعارات والرسايل"},
    "patient.messages.lead": {
        "en": "Doctor-authored text stays in the language the doctor wrote it. The prototype never translates it.",
        "ar-EG": "كلام الطبيب بيفضل باللغة اللي كتب بيها. النموذج مابيترجمهوش.",
    },
    "patient.messages.from_doctor": {"en": "From your doctor", "ar-EG": "من طبيبك"},
    "patient.messages.notification_read_blocked": {
        "en": "Marking a notification read requires a completed review, which needs real-model authority. The prototype keeps the state unchanged.",
        "ar-EG": "تعليم الإشعار كمقروء محتاج مراجعة مكتملة، والمراجعة محتاجة تصريح للنموذج الحقيقي. النموذج بيسيب الحالة زي ما هي.",
    },
    "patient.messages.durable_history_note": {
        "en": "Durable notification history is a design item; this build keeps demonstration state in the browser session only.",
        "ar-EG": "سجل الإشعارات الدائم بند تصميم؛ النسخة دي بتحتفظ بحالة العرض في جلسة المتصفح بس.",
    },
    "patient.messages.original_language_tag": {"en": "original language", "ar-EG": "اللغة الأصلية"},

    # ---------------------------------------------------------------- patient history
    "patient.history.title": {"en": "History", "ar-EG": "السجل"},
    "patient.history.lead": {
        "en": "A read-only timeline in the prototype. The live endpoint is paginated and returns an empty list on a fresh database.",
        "ar-EG": "خط زمني للقراءة بس في النموذج. المسار الحقيقي بيترقّم صفحات وبيرجع قائمة فاضية على قاعدة بيانات جديدة.",
    },
    "patient.history.kind_assessment": {"en": "Assessment", "ar-EG": "تقييم"},
    "patient.history.kind_review": {"en": "Review", "ar-EG": "مراجعة"},
    "patient.history.kind_message": {"en": "Message", "ar-EG": "رسالة"},

    # ---------------------------------------------------------------- doctor
    "doctor.nav.patients": {"en": "Assigned patients", "ar-EG": "المرضى المسندين"},
    "doctor.nav.assessments": {"en": "Assessments", "ar-EG": "التقييمات"},
    "doctor.nav.scientific": {"en": "Scientific result", "ar-EG": "النتيجة العلمية"},
    "doctor.nav.review": {"en": "Decision & follow-up", "ar-EG": "القرار والمتابعة"},
    "doctor.nav.notifications": {"en": "Notifications", "ar-EG": "الإشعارات"},
    "doctor.nav.history": {"en": "Durable history (design)", "ar-EG": "السجل الدائم (تصميم)"},
    "doctor.dashboard.title": {"en": "Doctor dashboard", "ar-EG": "لوحة الطبيب"},
    "doctor.dashboard.lead": {
        "en": "Research-only review workspace. Scores are the calibrated research score, never an individual disease probability.",
        "ar-EG": "مساحة مراجعة بحثية فقط. الدرجات هي درجة البحث المُعايرة، وعمرها ما بتكون احتمال مرض لشخص بعينه.",
    },
    "doctor.dashboard.assigned": {"en": "Assigned patient", "ar-EG": "مريض مسند"},
    "doctor.dashboard.assignment_id": {"en": "Assignment", "ar-EG": "الإسناد"},
    "doctor.dashboard.not_reviewed": {"en": "Not reviewed", "ar-EG": "مااتراجعتش"},
    "doctor.dashboard.open": {"en": "Open assessment", "ar-EG": "افتح التقييم"},
    "doctor.dashboard.pending_count": {"en": "Awaiting your review", "ar-EG": "مستنية مراجعتك"},
    "doctor.dashboard.research_only": {
        "en": "RESEARCH_ONLY — serving eligibility is research, and clinical use is not authorized.",
        "ar-EG": "RESEARCH_ONLY — الأهلية للخدمة بحثية، والاستخدام الإكلينيكي مش مصرح بيه.",
    },
    "doctor.assessment.title": {"en": "Assessment review", "ar-EG": "مراجعة التقييم"},
    "doctor.assessment.snapshot": {"en": "Immutable input snapshot", "ar-EG": "نسخة المدخلات غير القابلة للتغيير"},
    "doctor.assessment.snapshot_note": {
        "en": "The snapshot is immutable. It is displayed exactly as recorded, with its digest, and cannot be edited from this screen.",
        "ar-EG": "نسخة المدخلات غير قابلة للتغيير. بتتعرض زي ما اتسجلت بالظبط مع بصمتها، وماينفعش تتعدل من الشاشة دي.",
    },
    "doctor.assessment.snapshot_sha": {"en": "Snapshot SHA-256", "ar-EG": "بصمة النسخة SHA-256"},
    "doctor.assessment.provenance": {"en": "Input provenance", "ar-EG": "مصدر المدخلات"},
    "doctor.assessment.original_report": {"en": "Original report preview", "ar-EG": "معاينة التقرير الأصلي"},
    "doctor.assessment.report_unavailable": {
        "en": "The operator OCR worker is not part of this build, so the stored report bytes are not available here.",
        "ar-EG": "عامل OCR مش جزء من النسخة دي، فبايتات التقرير المخزنة مش متاحة هنا.",
    },
    "doctor.assessment.values": {"en": "Panel values as submitted", "ar-EG": "قيم اللوحة زي ما اتقدمت"},
    "doctor.assessment.review_state_row": {"en": "Review", "ar-EG": "المراجعة"},
    "doctor.assessment.ocr_not_verified": {
        "en": "OCR-confirmed values were confirmed by the patient, not verified by a clinician.",
        "ar-EG": "القيم المؤكدة بعد OCR أكدها المريض، ومش متحققة من طبيب.",
    },

    # ---------------------------------------------------------------- scientific result
    "doctor.scientific.title": {"en": "Scientific result", "ar-EG": "النتيجة العلمية"},
    "doctor.scientific.fixture_notice": {
        "en": "This screen renders the pinned IBEE doctor fixture or the pinned engine's exact output for a fabricated input. No model was executed.",
        "ar-EG": "الشاشة دي بتعرض نسخة IBEE المثبتة للطبيب أو مخرجات المحرك المثبت بالظبط لمدخل مصطنع. مفيش نموذج اتشغل.",
    },
    "doctor.scientific.evidence_class": {"en": "Evidence class (from the payload)", "ar-EG": "تصنيف الدليل (من البيانات)"},
    "doctor.scientific.lifecycle_state": {"en": "Lifecycle state", "ar-EG": "حالة دورة الحياة"},
    "doctor.scientific.inference_text": {"en": "Upstream inference text", "ar-EG": "نص الاستدلال من المصدر"},
    "doctor.scientific.fabricated_identity": {
        "en": "This payload declares its own fabricated artifact identity. It is test material and is not the D-047 model.",
        "ar-EG": "البيانات دي معلنة هوية أثر مصطنعة خاصة بيها. دي مادة اختبار ومش نموذج D-047.",
    },
    "doctor.scientific.scenario": {"en": "Demonstration payload", "ar-EG": "بيانات العرض"},
    "doctor.scientific.score": {"en": "Calibrated research score", "ar-EG": "درجة البحث المُعايرة"},
    "doctor.scientific.score_scale": {"en": "Scale", "ar-EG": "المقياس"},
    "doctor.scientific.score_scale_zero_one": {"en": "zero to one (research scale)", "ar-EG": "من صفر لواحد (مقياس بحثي)"},
    "doctor.scientific.score_not_percent": {
        "en": "Not a percentage. Not an individual probability of disease. Not a threshold category.",
        "ar-EG": "مش نسبة مئوية. مش احتمال مرض لشخص. مش فئة مبنية على حد فاصل.",
    },
    "doctor.scientific.raw_score": {"en": "Raw model score", "ar-EG": "درجة النموذج الخام"},
    "doctor.scientific.raw_log_odds": {"en": "Raw model log-odds", "ar-EG": "log-odds الخام للنموذج"},
    "doctor.scientific.calibrated_log_odds": {"en": "Calibrated log-odds", "ar-EG": "log-odds مُعايرة"},
    "doctor.scientific.model_identity": {"en": "Model & protocol", "ar-EG": "النموذج والبروتوكول"},
    "doctor.scientific.bundle": {"en": "Bundle", "ar-EG": "الحزمة"},
    "doctor.scientific.profile": {"en": "Execution profile", "ar-EG": "ملف التنفيذ"},
    "doctor.scientific.protocol": {"en": "Protocol", "ar-EG": "البروتوكول"},
    "doctor.scientific.model_id": {"en": "Model", "ar-EG": "النموذج"},
    "doctor.scientific.shap_title": {"en": "SHAP — grouped signed contributions", "ar-EG": "SHAP — المساهمات مجمّعة بإشارتها"},
    "doctor.scientific.shap_scale": {
        "en": "Scale: calibrated_log_odds (signed movement from the model reference background)",
        "ar-EG": "المقياس: calibrated_log_odds (حركة بإشارة من خلفية النموذج المرجعية)",
    },
    "doctor.scientific.shap_definition": {
        "en": "Bar length: relative magnitude = abs(shap_value) / sum(abs(shap_value) for all five panel features)",
        "ar-EG": "طول العمود: الحجم النسبي = abs(shap_value) / مجموع abs(shap_value) للخانات الخمسة",
    },
    "doctor.scientific.shap_legend_positive": {"en": "toward higher calibrated log-odds", "ar-EG": "ناحية log-odds مُعايرة أعلى"},
    "doctor.scientific.shap_legend_negative": {"en": "toward lower calibrated log-odds", "ar-EG": "ناحية log-odds مُعايرة أقل"},
    "doctor.scientific.shap_legend_zero": {"en": "exactly zero contribution", "ar-EG": "مساهمة صفر بالظبط"},
    "doctor.scientific.shap_table": {"en": "Exact values", "ar-EG": "القيم بالظبط"},
    "doctor.scientific.shap_value": {"en": "SHAP value", "ar-EG": "قيمة SHAP"},
    "doctor.scientific.shap_relative": {"en": "Relative magnitude", "ar-EG": "الحجم النسبي"},
    "doctor.scientific.shap_rank": {"en": "Rank", "ar-EG": "الترتيب"},
    "doctor.scientific.shap_tie": {"en": "Tie group", "ar-EG": "مجموعة التعادل"},
    "doctor.scientific.shap_none": {"en": "—", "ar-EG": "—"},
    "doctor.scientific.shap_check": {
        "en": "Definition check (recomputed from this payload's own values): {result}",
        "ar-EG": "مراجعة التعريف (معاد حسابها من قيم البيانات دي): {result}",
    },
    "doctor.scientific.shap_check_pass": {"en": "PASS", "ar-EG": "ناجحة"},
    "doctor.scientific.shap_check_fail": {"en": "FAIL", "ar-EG": "فاشلة"},
    "doctor.scientific.shap_sum_check": {
        "en": "Additivity check on the payload: {result}",
        "ar-EG": "مراجعة الجمع على البيانات: {result}",
    },
    "doctor.scientific.features_title": {"en": "Feature explanations", "ar-EG": "شرح العوامل"},
    "doctor.scientific.feature_meaning": {"en": "What this feature means", "ar-EG": "العامل ده معناه إيه"},
    "doctor.scientific.feature_relevance": {"en": "General medical relevance", "ar-EG": "الأهمية الطبية العامة"},
    "doctor.scientific.feature_heart": {"en": "Relationship to the heart", "ar-EG": "علاقته بالقلب"},
    "doctor.scientific.feature_submitted": {"en": "Submitted value", "ar-EG": "القيمة المتقدمة"},
    "doctor.scientific.feature_contribution": {"en": "Model contribution", "ar-EG": "مساهمة النموذج"},
    "doctor.scientific.feature_limitations": {"en": "Limitations", "ar-EG": "الحدود"},
    "doctor.scientific.feature_references": {"en": "Knowledge references", "ar-EG": "مراجع المعرفة"},
    "doctor.scientific.reference_review_pending": {
        "en": "PENDING_CLINICAL_CONTENT_REVIEW",
        "ar-EG": "PENDING_CLINICAL_CONTENT_REVIEW",
    },
    "doctor.scientific.overall": {"en": "Overall explanation", "ar-EG": "الشرح العام"},
    "doctor.scientific.overall_rule": {"en": "Selection rule", "ar-EG": "قاعدة الاختيار"},
    "doctor.scientific.lime_title": {"en": "LIME — local surrogate", "ar-EG": "LIME — تقريب محلي"},
    "doctor.scientific.lime_certified": {"en": "CERTIFIED", "ar-EG": "CERTIFIED"},
    "doctor.scientific.lime_withheld": {"en": "WITHHELD — quality not met", "ar-EG": "محجوب — الجودة مش مستوفاة"},
    "doctor.scientific.lime_withheld_note": {
        "en": "Weights are withheld. No fallback weights are substituted, and the SHAP bars above are not relabelled as LIME.",
        "ar-EG": "الأوزان محجوبة. مفيش أوزان بديلة بتتحط، وأعمدة SHAP اللي فوق مايتسماش LIME.",
    },
    "doctor.scientific.lime_not_accuracy": {
        "en": "LIME describes a local surrogate around this input. It is not diagnostic accuracy, not causation and not SHAP.",
        "ar-EG": "LIME بيوصف نموذج تقريبي محلي حوالين الإدخال ده. مش دقة تشخيصية ولا سببية ولا SHAP.",
    },
    "doctor.scientific.lime_axis": {
        "en": "Bar length is proportional to |weight|; the largest |weight| fills the track.",
        "ar-EG": "طول العمود متناسب مع |weight|؛ وأكبر |weight| بيملأ الشريط كله.",
    },
    "doctor.scientific.lime_scale_row": {
        "en": "Scale: {scale}",
        "ar-EG": "المقياس: {scale}",
    },
    "doctor.scientific.lime_quality": {"en": "Quality evidence (as recorded)", "ar-EG": "أدلة الجودة (زي ما اتسجلت)"},
    "doctor.scientific.calibration_title": {"en": "Calibration", "ar-EG": "المعايرة"},
    "doctor.scientific.calibration_identity": {"en": "Identity", "ar-EG": "المعادلة"},
    "doctor.scientific.calibration_intercept": {"en": "Intercept", "ar-EG": "التقاطع"},
    "doctor.scientific.calibration_slope": {"en": "Slope", "ar-EG": "الميل"},
    "doctor.scientific.calibration_prevalence": {"en": "Development prevalence", "ar-EG": "انتشار التطوير"},
    "doctor.scientific.calibration_fit_scope": {"en": "Fit scope", "ar-EG": "نطاق الملاءمة"},
    "doctor.scientific.dispersion_title": {"en": "Fold dispersion (descriptive)", "ar-EG": "تشتت الطيّات (وصفي)"},
    "doctor.scientific.dispersion_note": {
        "en": "Descriptive sensitivity across validation splits. Not a patient confidence interval and not epistemic uncertainty for this person.",
        "ar-EG": "حساسية وصفية بين تقسيمات التحقق. مش فترة ثقة للمريض ومش عدم يقين معرفي للشخص ده.",
    },
    "doctor.scientific.limitations_title": {"en": "Scientific limitations", "ar-EG": "الحدود العلمية"},
    "doctor.scientific.notices_title": {"en": "Notices carried by the payload", "ar-EG": "تنبيهات جاية مع البيانات"},
    "doctor.scientific.review_notice": {
        "en": "Medical knowledge text is pending clinical-content review and is not approved for real-world clinical use.",
        "ar-EG": "النص الطبي مستني مراجعة محتوى إكلينيكي، ومش معتمد للاستخدام الإكلينيكي الحقيقي.",
    },
    "doctor.scientific.no_scientific": {
        "en": "No scientific result is available for this assessment. The engine still supplies the status and the reason; nothing is substituted.",
        "ar-EG": "مفيش نتيجة علمية متاحة للتقييم ده. المحرك لسه بيوفر الحالة والسبب؛ ومفيش أي حاجة بتتعوض.",
    },
    "doctor.scientific.binding": {"en": "Result binding", "ar-EG": "ربط النتيجة"},
    "doctor.scientific.contract_version": {"en": "Contract", "ar-EG": "العقد"},

    # ---------------------------------------------------------------- doctor review
    "doctor.review.title": {"en": "Decision & follow-up (simulated)", "ar-EG": "القرار والمتابعة (محاكاة)"},
    "doctor.review.lead": {
        "en": "The live review and follow-up operations are BLOCKED-AI: they need a durable result row that only real-model authority can create. Everything on this screen is simulated and writes nothing.",
        "ar-EG": "عمليات المراجعة والمتابعة الحقيقية BLOCKED-AI: محتاجة سجل نتيجة دائم مفيش حد يقدر يعمله غير تصريح النموذج الحقيقي. كل حاجة في الشاشة دي محاكاة ومابتكتبش حاجة.",
    },
    "doctor.review.decision": {"en": "Decision", "ar-EG": "القرار"},
    "doctor.review.accepted": {"en": "Accept the research output", "ar-EG": "اقبل النتيجة البحثية"},
    "doctor.review.rejected": {"en": "Reject the research output", "ar-EG": "ارفض النتيجة البحثية"},
    "doctor.review.reassess": {"en": "Request reassessment", "ar-EG": "اطلب تقييم جديد"},
    "doctor.review.rationale": {"en": "Rationale (kept in the language you write)", "ar-EG": "التعليل (بيفضل باللغة اللي كتبت بيها)"},
    "doctor.review.reason_code": {"en": "Reason code", "ar-EG": "كود السبب"},
    "doctor.review.expected_state": {"en": "Expected state (CAS)", "ar-EG": "الحالة المتوقعة (CAS)"},
    "doctor.review.submit": {"en": "Record decision (simulated)", "ar-EG": "سجّل القرار (محاكاة)"},
    "doctor.review.recorded": {
        "en": "Simulated review recorded in this browser session only: {decision}.",
        "ar-EG": "مراجعة محاكاة اتسجلت في جلسة المتصفح دي بس: {decision}.",
    },
    "doctor.review.not_diagnosis": {
        "en": "Accepting is a workflow decision, not a diagnosis and not a clinical authorization.",
        "ar-EG": "القبول قرار سير عمل، مش تشخيص ومش تصريح إكلينيكي.",
    },
    "doctor.review.prescription_title": {"en": "Educational prescription preview", "ar-EG": "معاينة روشتة تعليمية"},
    "doctor.review.prescription_note": {
        "en": "Educational, non-prescriptive follow-up only. The prototype shows the shape of the message; it is not medical advice and cannot be sent.",
        "ar-EG": "متابعة تعليمية غير علاجية بس. النموذج بيوضح شكل الرسالة؛ وهي مش نصيحة طبية وماينفعش تتبعت.",
    },
    "doctor.review.prescription_placeholder": {
        "en": "e.g. Bring your resting ECG report to the next visit and discuss the research summary with your doctor.",
        "ar-EG": "مثال: هات تقرير رسم القلب أثناء الراحة في الزيارة الجاية، واتكلم مع طبيبك عن ملخص البحث.",
    },
    "doctor.review.followup_status": {"en": "Follow-up state", "ar-EG": "حالة المتابعة"},
    "doctor.review.blocked_live": {
        "en": "Live state: BLOCKED-AI (409 review_transition_conflict on a database without a result row).",
        "ar-EG": "الحالة الحقيقية: BLOCKED-AI (409 review_transition_conflict على قاعدة بيانات من غير سجل نتيجة).",
    },
    "doctor.review.state_after": {"en": "State after the simulated decision", "ar-EG": "الحالة بعد القرار المحاكى"},
    "doctor.review.clinician_text_original": {
        "en": "Clinician-authored free text is shown exactly as written, in its original language, in both UI languages.",
        "ar-EG": "كلام الطبيب بيتعرض زي ما اتكتب بالظبط، بلغته الأصلية، في لغتي الواجهة.",
    },

    # ---------------------------------------------------------------- doctor notifications/history
    "doctor.notif.title": {"en": "Notifications (design)", "ar-EG": "الإشعارات (تصميم)"},
    "doctor.notif.lead": {
        "en": "No notification is produced without a completed review, and reading one is BLOCKED-AI. This screen is a design reference.",
        "ar-EG": "مفيش إشعار بيتعمل من غير مراجعة مكتملة، وتعليمه كمقروء BLOCKED-AI. الشاشة دي مرجع تصميم.",
    },
    "doctor.history.title": {"en": "Durable history (design)", "ar-EG": "السجل الدائم (تصميم)"},
    "doctor.history.lead": {
        "en": "The live longitudinal history endpoint returns an empty list on a fresh database. The rows below illustrate the intended shape.",
        "ar-EG": "مسار السجل الطولي الحقيقي بيرجع قائمة فاضية على قاعدة بيانات جديدة. الصفوف تحت بتوضح الشكل المقصود.",
    },

    # ---------------------------------------------------------------- design-only preview
    "design.banner": {
        "en": "DESIGN-ONLY PREVIEW — fabricated content. Not implemented, not authorized, and not part of the patient app. It cannot be reached from a patient-role screen.",
        "ar-EG": "معاينة تصميم فقط — محتوى مصطنع. مش متنفذة ومش مصرح بها ومش جزء من تطبيق المريض. وماينفعش توصلها من شاشة المريض.",
    },
    "design.gate_title": {"en": "Design reference area", "ar-EG": "منطقة مرجع التصميم"},
    "design.gate_lead": {
        "en": "The future, richer patient explanation is a design study. It exists here so the React and Flutter teams can see the intended layout. It reads its own fabricated file and never the doctor payload.",
        "ar-EG": "شرح المريض الأغنى في المستقبل دراسة تصميم. موجود هنا عشان فرق React وFlutter تشوف الشكل المقصود. بيقرأ ملف مصطنع خاص بيه، وعمره ما بيقرأ بيانات الطبيب.",
    },
    "design.gate_check": {
        "en": "I understand this screen is a design study with fabricated values, not an authorized patient feature.",
        "ar-EG": "فاهم إن الشاشة دي دراسة تصميم بقيم مصطنعة، ومش خاصية مصرح بها للمريض.",
    },
    "design.gate_open": {"en": "Open the design study", "ar-EG": "افتح دراسة التصميم"},
    "design.title": {"en": "Future patient explanation — design study", "ar-EG": "شرح المريض في المستقبل — دراسة تصميم"},
    "design.fabricated_tag": {"en": "FABRICATED EXAMPLE", "ar-EG": "مثال مصطنع"},
    "design.score_label": {"en": "Research score (fabricated example)", "ar-EG": "درجة البحث (مثال مصطنع)"},
    "design.score_scale": {"en": "0–1 research scale", "ar-EG": "مقياس بحثي 0–1"},
    "design.score_disclaimer": {
        "en": "This is an educational research-model output on a zero-to-one scale. It is not your probability of having coronary artery disease and not a prediction of a future event.",
        "ar-EG": "ده ناتج تعليمي من نموذج بحثي على مقياس من صفر لواحد. مش احتمال إن عندك مرض في شرايين القلب، ومش توقع لحاجة تحصل في المستقبل.",
    },
    "design.overall": {"en": "Overall explanation", "ar-EG": "الشرح العام"},
    "doctor.scientific.fixture_origin": {
        "en": "Fixture origin: {origin}",
        "ar-EG": "مصدر النسخة: {origin} — نسخة محفوظة مرة واحدة، مش تشغيل للنموذج هنا.",
    },
    "app.no_model_execution": {
        "en": "The model is not executed by this build; every scientific value is a stored fixture.",
        "ar-EG": "النموذج مايتشغلش في البيلد ده؛ كل قيمة علمية نسخة محفوظة.",
    },
    "design.overall_rule": {
        "en": "Fabricated example: up to three largest non-zero contributions, ties keep panel order.",
        "ar-EG": "مثال مصطنع: أكبر تلات إسهامات مش صفرية، ولو فيه تعادل بيتحفظ ترتيب الخانات الخمسة.",
    },
    "design.features": {"en": "What influenced this example", "ar-EG": "إيه اللي أثّر في المثال ده"},
    "design.feature_meaning": {"en": "What it means", "ar-EG": "معناه إيه"},
    "design.feature_relevance": {"en": "Why it matters in general", "ar-EG": "ليه مهم بشكل عام"},
    "design.feature_value": {"en": "The value in this example", "ar-EG": "القيمة في المثال ده"},
    "design.feature_direction": {"en": "Direction in this example", "ar-EG": "الاتجاه في المثال ده"},
    "design.feature_magnitude": {"en": "Relative magnitude (same definition as the research view)", "ar-EG": "الحجم النسبي (نفس تعريف عرض البحث)"},
    "design.value_numeric": {"en": "{value} {unit}", "ar-EG": "{value} {unit}"},
    "design.value_code": {"en": "{value}", "ar-EG": "{value}"},
    "design.limit_fabricated": {
        "en": "This example is fabricated to show a layout. It is not a result for any person and it comes from no persisted record.",
        "ar-EG": "المثال ده مصطنع عشان يوضح الشكل. مش نتيجة لأي شخص ومش جاي من أي سجل مخزن.",
    },
    "design.limit_not_probability": {
        "en": "The research score is on a zero-to-one research scale. It is not a percentage chance of disease, and it must not be shown as one.",
        "ar-EG": "درجة البحث على مقياس بحثي من صفر لواحد. مش نسبة احتمال مرض، وماينفعش تتعرض كإنها كده.",
    },
    "design.limit_no_band": {
        "en": "No clinical risk band, threshold or category is defined or implied by this example.",
        "ar-EG": "مفيش فئة خطر إكلينيكية ولا حد فاصل ولا تصنيف متعرّف أو مفهوم من المثال ده.",
    },
    "design.limit_no_advice": {
        "en": "Nothing here is a diagnosis, a treatment suggestion or a reason to change care.",
        "ar-EG": "مفيش هنا تشخيص ولا اقتراح علاج ولا سبب لتغيير أي رعاية.",
    },
    "design.limit_pending_review": {
        "en": "Review is still pending in this example, and pending review is not an accepted assessment.",
        "ar-EG": "المراجعة لسه مستنية في المثال ده، والاستنيا مش تقييم مقبول.",
    },
    "design.magnitude_note": {
        "en": "Bars use the same relative-magnitude definition as the doctor research view. A longer bar is not a larger medical risk.",
        "ar-EG": "الأعمدة بتستخدم نفس تعريف الحجم النسبي اللي في عرض البحث للطبيب. العمود الأطول مش معناه خطر طبي أكبر.",
    },
    "design.direction_up": {"en": "toward higher model output", "ar-EG": "ناحية مخرجات أعلى للنموذج"},
    "design.direction_down": {"en": "toward lower model output", "ar-EG": "ناحية مخرجات أقل للنموذج"},
    "design.direction_flat": {"en": "no contribution in this example", "ar-EG": "مفيش مساهمة في المثال ده"},
    "design.limitations": {"en": "What this example does not tell you", "ar-EG": "المثال ده مايقولكش إيه"},
    "design.status": {"en": "Review status in this example", "ar-EG": "حالة المراجعة في المثال ده"},
    "design.not_patient_app": {
        "en": "A patient-role session cannot open this study; the gateway is a separate reviewer-only area.",
        "ar-EG": "جلسة المريض ماينفعش تفتح الدراسة دي؛ البوابة منطقة منفصلة للمراجع بس.",
    },
    "design.no_real_result": {
        "en": "The study reads data/design_preview/patient_future_example.json and nothing else. It does not read a persisted result and does not consume the doctor projection.",
        "ar-EG": "الدراسة بتقرأ data/design_preview/patient_future_example.json وبس. مابتقراش نتيجة مخزنة ومابتفيدش من نسخة الطبيب.",
    },

    # ---------------------------------------------------------------- transport & client behaviour
    # These are *client* states, never scientific statements. Each one maps to a
    # typed error in term1_dashboard.transport so the UI can render a specific,
    # non-enumerating message instead of a raw server string.
    "transport.demo": {"en": "Demo transport (pinned fixtures)", "ar-EG": "نقل تجريبي (نسخ مثبتة)"},
    "transport.http": {"en": "HTTP transport (prepared)", "ar-EG": "نقل HTTP (متجهز)"},
    "transport.demo_note": {
        "en": "The default transport reads the pinned IBEE fixtures in-process. It answers reads and refuses every write explicitly.",
        "ar-EG": "النقل الافتراضي بيقرأ نسخ IBEE المثبتة داخل العملية. بيرد على القراءات وبيرفض كل كتابة بشكل صريح.",
    },
    "transport.http_note": {
        "en": "Real-backend mode is prepared but not the default: it needs an explicit base URL and an explicit enablement after Central approval.",
        "ar-EG": "وضع السيرفر الحقيقي متجهز لكنه مش الافتراضي: محتاج عنوان أساسي صريح وتفعيل صريح بعد موافقة المركز.",
    },
    "transport.no_fallback": {
        "en": "There is no fallback between transports: a refused or failed request is shown as an error state, never replaced with fixture data.",
        "ar-EG": "مفيش رجوع تلقائي بين النقلين: أي طلب مرفوض أو فاشل بيتعرض كحالة خطأ، وعمره ما بيتستبدل ببيانات مثبتة.",
    },
    "transport.capability": {"en": "Capability", "ar-EG": "القدرة"},
    "transport.state": {"en": "State", "ar-EG": "الحالة"},
    "transport.d5c": {"en": "D5-C dependency", "ar-EG": "اعتماد D5-C"},
    "transport.served_by_d5b": {"en": "D5-B serves it", "ar-EG": "متاح في D5-B"},
    "transport.demo_answers": {"en": "Demo transport answers", "ar-EG": "النقل التجريبي بيرد"},
    "transport.pending_d5c": {
        "en": "Pending D5-C — no route is served, so the client shows an explicit unavailable state.",
        "ar-EG": "مستني D5-C — مفيش مسار متاح، فالعميل بيعرض حالة عدم إتاحة صريحة.",
    },
    "transport.blocked_scope": {
        "en": "Route served, refused by SAFE_SCOPE today: the client may send it and must render the refusal.",
        "ar-EG": "المسار متاح، لكن SAFE_SCOPE بيرفضه حاليًا: العميل ممكن يبعته ولازم يعرض الرفض.",
    },
    "transport.served": {"en": "Served by D5-B", "ar-EG": "متاح في D5-B"},
    "transport.demo_unavailable": {
        "en": "Not performed by the demo transport",
        "ar-EG": "مش بينفذها النقل التجريبي",
    },
    "transport.error_title": {"en": "Client behaviour", "ar-EG": "سلوك العميل"},
    "transport.error_lead": {
        "en": "Every failure below has a typed client state and a bilingual message. None of them is retried into a fabricated answer.",
        "ar-EG": "كل فشل تحت ليه حالة عميل محددة ورسالة باللغتين. ومفيش واحد فيهم بيتعاد تلقائيًا لناتج مصطنع.",
    },
    "client.error_session_expired": {
        "en": "Your session has expired. Sign in again; the request was not retried.",
        "ar-EG": "جلستك انتهت. سجّل الدخول تاني؛ والطلب ما اتعادش.",
    },
    "client.error_invalid_request": {
        "en": "Some values were rejected. Check the highlighted fields and try again.",
        "ar-EG": "في قيم اترفضت. راجع الحقول المعلّمة وحاول تاني.",
    },
    "client.error_conflict": {
        "en": "This record changed since it was loaded (review version or idempotency conflict). Reload before retrying.",
        "ar-EG": "السجل ده اتغير بعد ما اتحمّل (تعارض إصدار المراجعة أو تكرار الطلب). حمّله تاني قبل الإعادة.",
    },
    "client.error_unavailable": {
        "en": "The backend could not be reached or returned an error. Nothing was fabricated in its place.",
        "ar-EG": "تعذر الوصول للسيرفر أو رجّع خطأ. ومفيش حاجة اتلفقت مكانه.",
    },
    "client.error_refused": {
        "en": "The request was refused. The reason code is shown without disclosing whether the record exists.",
        "ar-EG": "الطلب اترفض. كود السبب بيتعرض من غير ما نقول إذا كان السجل موجود ولا لأ.",
    },
    "client.error_unsupported": {
        "en": "This capability is not served yet, so the client shows an explicit unavailable state instead of guessing.",
        "ar-EG": "القدرة دي لسه مش متاحة، فالعميل بيعرض حالة عدم إتاحة صريحة بدل ما يخمّن.",
    },
    "client.error_demo_read_only": {
        "en": "The demo transport performs no writes. Switch to the prepared HTTP transport after Central approval to record this.",
        "ar-EG": "النقل التجريبي مابيكتبش. حوّل لنقل HTTP المتجهز بعد موافقة المركز عشان تسجل ده.",
    },
    "client.timeout": {
        "en": "Requests time out after a fixed interval; a timeout is an error, not an empty success.",
        "ar-EG": "الطلبات بتنتهي مهلتها بعد وقت محدد؛ والمهلة بتتعتبر خطأ مش نجاح فاضي.",
    },
    "client.loading": {
        "en": "Long operations show a loading state and poll only the lifecycle status until a terminal state.",
        "ar-EG": "العمليات الطويلة بتعرض حالة تحميل وبتتابع حالة دورة الحياة بس لحد حالة نهائية.",
    },
    "client.upload_limits": {
        "en": "Uploads accept PDF, PNG or JPEG up to 5 MiB. Anything else is rejected before it leaves the client.",
        "ar-EG": "الرفع بيقبل PDF أو PNG أو JPEG لحد 5 ميجابايت. وأي حاجة تانية بترفض قبل ما تسيب العميل.",
    },
    "client.non_enumerating": {
        "en": "A 404 and a 403 are rendered identically: the client never reveals whether another account's record exists.",
        "ar-EG": "الـ404 والـ403 بيتعرضوا بنفس الشكل: العميل عمره ما بيكشف إذا كان سجل حساب تاني موجود.",
    },

    # ---------------------------------------------------------------- evidence
    "evidence.title": {"en": "Reviewer evidence", "ar-EG": "أدلة المراجع"},
    "evidence.lead": {
        "en": "Contract validation, fixture pins and boundary checks computed live from the files in this build.",
        "ar-EG": "التحقق من العقد وتثبيت النسخ وفحوص الحدود، محسوبة مباشرة من ملفات النسخة دي.",
    },
    "evidence.pins": {"en": "Pinned source files", "ar-EG": "الملفات المثبتة"},
    "evidence.contract": {"en": "Contract validation", "ar-EG": "التحقق من العقد"},
    "evidence.boundary": {"en": "Patient boundary", "ar-EG": "حد المريض"},
    "evidence.shap": {"en": "SHAP semantics", "ar-EG": "دلالات SHAP"},
    "evidence.languages": {"en": "Language coverage", "ar-EG": "تغطية اللغات"},
    "evidence.pass": {"en": "PASS", "ar-EG": "ناجح"},
    "evidence.fail": {"en": "FAIL", "ar-EG": "فاشل"},
    "evidence.sha": {"en": "SHA-256", "ar-EG": "SHA-256"},
    "evidence.source_revision": {"en": "Source revision", "ar-EG": "مراجعة المصدر"},
    # ---------------------------------------------------------------- proposed Patient B study
    "patient_b.title": {"en": "Proposed Patient B — design study", "ar-EG": "المريض B المقترح — دراسة تصميم"},
    "patient_b.gate_title": {"en": "Proposed Patient B — design study gate", "ar-EG": "المريض B المقترح — بوابة دراسة التصميم"},
    "patient_b.banner": {
        "en": "DESIGN STUDY — the pinned IBEE-R1 proposed Patient B schema and its two fabricated bilingual examples, rendered for review only.",
        "ar-EG": "دراسة تصميم — مخطط المريض B المقترح المثبت من IBEE-R1 مع المثالين المصطنعين بالإنجليزي والعربي، للعرض والمراجعة بس.",
    },
    "patient_b.gate_lead": {
        "en": "Patient Display B is NOT authorized. This study shows the contract and bilingual content the future patient explanation would carry, so the client teams can design against it without any runtime authorization.",
        "ar-EG": "عرض المريض B مش مصرح بيه. الدراسة دي بتعرض العقد والمحتوى باللغتين اللي شرح المريض المستقبلي هيحمله، عشان فرق العمل تصمم عليه من غير أي تصريح تشغيلي.",
    },
    "patient_b.not_authorized": {
        "en": "activation_status = PATIENT_DISPLAY_B_NOT_AUTHORIZED · fixture_status = SYNTHETIC_DESIGN_TEST_ARTIFACT. Nothing on this screen is a patient response.",
        "ar-EG": "activation_status = PATIENT_DISPLAY_B_NOT_AUTHORIZED · fixture_status = SYNTHETIC_DESIGN_TEST_ARTIFACT. مفيش حاجة على الشاشة دي ردّ على مريض.",
    },
    "patient_b.gate_check": {
        "en": "I understand this is a fabricated design artifact, not a result and not a patient display.",
        "ar-EG": "فاهم إن ده أثر تصميم مصطنع، مش نتيجة ومش عرض لمريض.",
    },
    "patient_b.gate_open": {"en": "Open the design study", "ar-EG": "افتح دراسة التصميم"},
    "patient_b.schema_title": {"en": "What the study renders", "ar-EG": "الدراسة بتعرض إيه"},
    "patient_b.schema_note": {
        "en": "One pinned example per language: research score + limitations, overall explanation, five feature cards, LIME status, provenance, doctor review state and bilingual semantic parity.",
        "ar-EG": "مثال مثبت لكل لغة: درجة البحث والحدود، الشرح العام، خمس كروت للميزات، حالة LIME، المصدر، حالة مراجعة الطبيب، وتكافؤ المعنى بين اللغتين.",
    },
    "patient_b.refused": {
        "en": "The pinned example failed the design-only contract checks, so the screen refuses to draw it.",
        "ar-EG": "المثال المثبت فشل في فحوص عقد التصميم، فالشاشة بترفض تعرضه.",
    },
    "patient_b.not_patient_app": {
        "en": "This study is not reachable from a patient or doctor session: it lives in the separate reviewer area and no frontend switch can authorize patient display.",
        "ar-EG": "الدراسة دي مش متاحة من جلسة مريض أو طبيب: هي في منطقة المراجع المنفصلة، ومفيش أي مفتاح في الواجهة يقدر يصرح بعرض المريض.",
    },
    "patient_b.five_cards": {
        "en": "Exactly five feature cards in authoritative panel order; every sentence comes from the pinned payload.",
        "ar-EG": "خمس كروت للميزات بالظبط بترتيب اللوحة المعتمد؛ وكل جملة جاية من البيانات المثبتة.",
    },
    "patient_b.rank": {"en": "rank", "ar-EG": "الترتيب"},
    "patient_b.semantic_id": {"en": "Semantic id", "ar-EG": "المعرّف الدلالي"},
    "patient_b.provenance": {"en": "Provenance and clinical status", "ar-EG": "المصدر والحالة الإكلينيكية"},

    # ---------------------------------------------------------------- IBEE-R1 evidence & lifecycle
    # Copy only. The evidence *class* and the lifecycle state themselves always
    # come from the pinned payload; these strings label them for the UI.
    "evidence.class_fabricated": {
        "en": "Evidence class: FABRICATED_FIXTURE — repository test material, not a model execution.",
        "ar-EG": "تصنيف الدليل: FABRICATED_FIXTURE — مادة اختبار في المستودع، مش ناتج تشغيل نموذج.",
    },
    "evidence.class_genuine": {
        "en": "Evidence class: GENUINE_EDUCATIONAL_INFERENCE — a trusted upstream receipt verified an original-model result on synthetic educational inputs.",
        "ar-EG": "تصنيف الدليل: GENUINE_EDUCATIONAL_INFERENCE — إيصال موثوق من المصدر أكد ناتج النموذج الأصلي على مدخلات تعليمية صناعية.",
    },
    "evidence.class_unverified": {
        "en": "Evidence class: UNVERIFIED_UPSTREAM_PROVENANCE — the scientific values are withheld until the trusted boundary supplies proof.",
        "ar-EG": "تصنيف الدليل: UNVERIFIED_UPSTREAM_PROVENANCE — القيم العلمية محجوبة لحد ما حدود المصدر الموثوق تقدم الدليل.",
    },
    "evidence.class_unknown": {
        "en": "Evidence class: not declared by this payload. The dashboard does not guess a class.",
        "ar-EG": "تصنيف الدليل: مش معلن في البيانات دي. اللوحة مابتخمنش تصنيف.",
    },
    "evidence.class_label": {"en": "Evidence classification", "ar-EG": "تصنيف الدليل"},
    "evidence.trusted_upstream": {"en": "Trusted upstream", "ar-EG": "مصدر موثوق"},
    "evidence.basis": {"en": "Basis", "ar-EG": "الأساس"},
    "evidence.ibee_catalog_keys": {"en": "Pinned IBEE evidence & status messages", "ar-EG": "رسائل الدليل والحالة المثبتة في IBEE"},
    "evidence.proposed_patient_b": {"en": "Proposed Patient B (design only)", "ar-EG": "المريض B المقترح (تصميم بس)"},

    "evidence.no_backend": {
        "en": "No backend call is made by any screen. The dashboard is a static renderer over pinned JSON.",
        "ar-EG": "مفيش أي شاشة بتتصل بالسيرفر. اللوحة عارض ثابت فوق JSON مثبت.",
    },

    # ------------------------------------------------------------------ UI-R2
    # Connected application. Every string here describes a *served* behaviour or
    # an honest absence; none of them promises a capability the client cannot
    # reach, and none of them is a scientific claim.
    "connected.mode_label": {"en": "Connection", "ar-EG": "الاتصال"},
    "patient.lifecycle.state_not_reviewed": {
        "en": "Not reviewed yet",
        "ar-EG": "ما اتراجعتش لسه",
    },
    "patient.panel.record_missing": {
        "en": "Record as not available (with a reason)",
        "ar-EG": "سجّلها كغير متاحة (بسبب)",
    },
    "patient.panel.missing_reason": {"en": "Missing-value reason", "ar-EG": "سبب القيمة الناقصة"},
    "patient.panel.missing_reason_required": {
        "en": "Choose a reason for every optional value you leave empty.",
        "ar-EG": "اختار سبب لكل قيمة اختيارية تسيبها فاضية.",
    },
    "connected.mode_demo": {"en": "A · Standalone fabricated demonstration", "ar-EG": "أ · عرض توضيحي مستقل ببيانات مُصطنعة"},
    "connected.mode_connected": {"en": "B · Connected educational application", "ar-EG": "ب · تطبيق تعليمي متصل"},
    "connected.mode_demo_note": {
        "en": "Pinned fixtures only. No request leaves this process; every write is refused.",
        "ar-EG": "بيانات مثبتة بس. مفيش أي طلب بيخرج من البرنامج، وكل عملية كتابة بترفض.",
    },
    "connected.mode_connected_note": {
        "en": "Talks to the served D5-C application. The signed-in session decides the role, and a failed request is shown as a failure.",
        "ar-EG": "بيتكلم مع تطبيق D5-C اللي شغال. الجلسة المسجّلة هي اللي بتحدد الدور، وأي طلب بيفشل بيظهر كفشل.",
    },
    "connected.enter_demo": {"en": "Continue with the demonstration", "ar-EG": "كمّل بالعرض التوضيحي"},
    "connected.enter_connected": {"en": "Connect to a backend", "ar-EG": "اتصل بالباك إند"},
    "connected.base_url": {"en": "Backend base URL", "ar-EG": "عنوان الباك إند"},
    "connected.base_url_help": {
        "en": "For example http://127.0.0.1:8000. It is kept in this browser session and never written to a file.",
        "ar-EG": "مثال: http://127.0.0.1:8000. بيتحفظ في الجلسة دي بس ومش بيتكتب في أي ملف.",
    },
    "connected.no_backend": {
        "en": "No backend URL is configured. Set CARDIOASSIST_API_BASE_URL on the machine that runs the dashboard, or enter one here.",
        "ar-EG": "مفيش عنوان باك إند متظبط. ظبّط CARDIOASSIST_API_BASE_URL على الجهاز اللي بيشغّل اللوحة، أو اكتبه هنا.",
    },
    "connected.signin_title": {"en": "Sign in", "ar-EG": "تسجيل الدخول"},
    "connected.signin_lead": {
        "en": "The backend issues the session and states its role. This dashboard does not choose a role for a signed-in user.",
        "ar-EG": "الباك إند هو اللي بيدي الجلسة وبيقول دورها. اللوحة دي مش بتختار دور لمستخدم مسجّل.",
    },
    "connected.email": {"en": "Synthetic demo email", "ar-EG": "إيميل تجريبي مُصطنع"},
    "connected.password": {"en": "Password", "ar-EG": "كلمة السر"},
    "connected.signin": {"en": "Sign in", "ar-EG": "سجّل الدخول"},
    "connected.signout": {"en": "Sign out", "ar-EG": "تسجيل الخروج"},
    "connected.signout_note": {
        "en": "Signing out revokes the session on the backend and clears every value this browser held.",
        "ar-EG": "تسجيل الخروج بيلغي الجلسة على الباك إند وبيمسح كل قيمة كانت محفوظة في المتصفح.",
    },
    "connected.signed_out": {"en": "Signed out. The session was cleared.", "ar-EG": "تم تسجيل الخروج. الجلسة اتمسحت."},
    "connected.signed_out_offline": {
        "en": "Signed out locally. The backend could not be reached to revoke the session, and the token was discarded anyway.",
        "ar-EG": "تم تسجيل الخروج محليًا. الباك إند ما اتوصلناهوش لإلغاء الجلسة، والتوكن اترمى برضه.",
    },
    "connected.role_from_server": {"en": "Role from the backend session", "ar-EG": "الدور من جلسة الباك إند"},
    "connected.role_fixed": {
        "en": "The sidebar cannot change the role while connected: the session owns it.",
        "ar-EG": "الشريط الجانبي ما يقدرش يغيّر الدور وأنت متصل: الجلسة هي اللي بتملكه.",
    },
    "connected.not_signed_in": {"en": "This screen needs a signed-in session.", "ar-EG": "الشاشة دي محتاجة جلسة مسجّلة."},
    "connected.session_expired": {
        "en": "The session expired. Sign in again; nothing was retried automatically.",
        "ar-EG": "الجلسة انتهت. سجّل الدخول تاني؛ مفيش حاجة اتعادت تلقائيًا.",
    },
    "connected.backend_unavailable": {
        "en": "The backend could not be reached. No demonstration data is shown in its place.",
        "ar-EG": "ما قدرناش نوصل للباك إند. مش بنعرض بيانات توضيحية بدل منه.",
    },
    "connected.error_title": {"en": "The action did not complete", "ar-EG": "العملية ما اكتملتش"},
    "connected.error_hint": {
        "en": "The backend's answer is shown below unchanged. Nothing was retried and nothing was filled in.",
        "ar-EG": "رد الباك إند ظاهر تحت زي ما هو. مفيش حاجة اتعادت ومفيش حاجة اتملت من عندنا.",
    },
    "connected.retry": {"en": "Try again", "ar-EG": "جرّب تاني"},
    "connected.dismiss": {"en": "Dismiss", "ar-EG": "إغلاق"},
    "connected.loading": {"en": "Waiting for the backend…", "ar-EG": "مستنيين الباك إند…"},
    "connected.password_change_required": {
        "en": "This account must set a new password before it can use the application.",
        "ar-EG": "الحساب ده لازم يحدد كلمة سر جديدة قبل ما يستخدم التطبيق.",
    },
    "connected.temp_password_note": {
        "en": "The temporary secret is shown once, by the backend, at provisioning time. This dashboard does not store it.",
        "ar-EG": "السر المؤقت بيظهر مرة واحدة من الباك إند وقت الإنشاء. اللوحة دي مش بتحفظه.",
    },
    "connected.temp_secret_warning": {
        "en": "Copy it now: it is not retrievable again, and it is not kept in this session.",
        "ar-EG": "انسخه دلوقتي: مش هيتقري تاني، ومش محفوظ في الجلسة دي.",
    },
    "connected.new_password": {"en": "New password", "ar-EG": "كلمة سر جديدة"},
    "connected.current_password": {"en": "Current password", "ar-EG": "كلمة السر الحالية"},
    "connected.change_password": {"en": "Change password", "ar-EG": "غيّر كلمة السر"},
    "connected.password_changed": {
        "en": "Password changed. Other sessions were revoked by the backend.",
        "ar-EG": "كلمة السر اتغيرت. الباك إند ألغى الجلسات التانية.",
    },
    "connected.password_policy": {
        "en": "At least 12 bytes, at most 128, no control characters. The backend enforces it.",
        "ar-EG": "12 بايت على الأقل، 128 على الأكثر، ومن غير حروف تحكم. الباك إند هو اللي بيتحقق.",
    },
    "connected.nav_title": {"en": "Screens", "ar-EG": "الشاشات"},
    "connected.nav_overview": {"en": "Overview", "ar-EG": "نظرة عامة"},
    "connected.nav_profile": {"en": "Health profile", "ar-EG": "الملف الصحي"},
    "connected.nav_assessment": {"en": "New assessment", "ar-EG": "تقييم جديد"},
    "connected.nav_assessments": {"en": "My assessments", "ar-EG": "التقييمات"},
    "connected.nav_documents": {"en": "Reports & OCR", "ar-EG": "التقارير و OCR"},
    "connected.ocr_assessment.title": {
        "en": "Create an OCR-confirmed assessment",
        "ar-EG": "إنشاء تقييم مؤكد بـ OCR",
    },
    "connected.ocr_assessment.lead": {
        "en": "This submits the confirmed extraction you just reviewed. The backend reads the five values from that extraction itself.",
        "ar-EG": "ده بيبعت الاستخراج المؤكد اللي راجعته للتو. والباك إند هو اللي بيقرأ الخمس قيم من الاستخراج نفسه.",
    },
    "connected.ocr_assessment.identity_only": {
        "en": "The request carries identities only — document, extraction and version. It carries no feature values, so no value here can be substituted for the extraction.",
        "ar-EG": "الطلب بيحمل هويات بس — المستند والاستخراج والإصدار. ومش بيحمل أي قيم عناصر، فمفيش قيمة هنا تقدر تحل محل الاستخراج.",
    },
    "connected.ocr_assessment.refusal_note": {
        "en": "The deployment does not grant OCR-to-inference scope yet, so the backend may answer 403 ocr_inference_not_authorized. That refusal is shown as it arrives; the manual assessment stays available.",
        "ar-EG": "النشر لسه مش مانح صلاحية OCR للاستدلال، فالباك إند ممكن يرد بـ 403 ocr_inference_not_authorized. الرفض ده بيتعرض زي ما وصل؛ والتقييم اليدوي بيفضل متاح.",
    },
    "connected.ocr_assessment.submit": {
        "en": "Submit as OCR-confirmed",
        "ar-EG": "ابعت كمؤكد بـ OCR",
    },
    "connected.ocr_assessment.submitted": {
        "en": "The OCR-confirmed assessment was accepted by the backend.",
        "ar-EG": "التقييم المؤكد بـ OCR اتحفظ على الباك إند.",
    },
    "connected.nav_patient_science": {
        "en": "My research explanation",
        "ar-EG": "شرحي البحثي",
    },
    "patient.science.title": {
        "en": "Your scientific read",
        "ar-EG": "قراءتك العلمية",
    },
    "patient.science.lead": {
        "en": "This screen shows only what the backend sends for this assessment. The backend decides whether a scientific explanation may be shown at all.",
        "ar-EG": "الشاشة دي بتعرض بس اللي الباك إند بيبعته للتقييم ده. الباك إند هو اللي بيحدد إذا كان ممكن يتعرض شرح علمي أصلًا ولا لأ.",
    },
    "patient.science.language_note": {
        "en": "The presentation is fetched in the current language. Switching language re-renders the same assessment; it never submits another assessment or triggers inference.",
        "ar-EG": "العرض بيتجاب باللغة الحالية. تغيير اللغة بيعيد عرض نفس التقييم؛ وعمره ما بيبعت تقييم تاني ولا بيشغّل استدلال.",
    },
    "patient.science.pending_banner": {
        "en": "The patient scientific-read route is not served yet. This build contains the strict consumer, but it sends nothing and shows no science.",
        "ar-EG": "مسار القراءة العلمية للمريض لسه مش متاح على السيرفر. النسخة دي فيها المستقبِل الصارم، بس مش بتبعت حاجة ومش بتعرض أي محتوى علمي.",
    },
    "patient.science.pending_title": {
        "en": "Pending backend capability",
        "ar-EG": "قدرة مستنية من الباك إند",
    },
    "patient.science.pending_lead": {
        "en": "Until the route is verified, the ordinary patient workspace stays status-only. The capability table records the dependency; no switch here can change it.",
        "ar-EG": "لحد ما المسار يتحقق، مساحة المريض العادية بتفضل حالة فقط. جدول القدرات بيسجّل الاعتمادية؛ ومفيش أي مفتاح هنا يقدر يغيّرها.",
    },
    "patient.science.status_only_banner": {
        "en": "Status only. The backend did not authorize a scientific presentation for this assessment, so no score, contribution or explanation is shown.",
        "ar-EG": "حالة فقط. الباك إند ما صرّحش بعرض علمي للتقييم ده، فمفيش درجة ولا إسهام ولا شرح معروض.",
    },
    "patient.science.status_only_lead": {
        "en": "A status-only answer is the safe default, not an error. It stays status-only until a valid authorized scientific document arrives from the backend.",
        "ar-EG": "الإجابة بحالة فقط هي الوضع الآمن الافتراضي، مش خطأ. وبتفضل حالة فقط لحد ما يوصل مستند علمي صحيح ومصرّح بيه من الباك إند.",
    },
    "patient.science.authorized_banner": {
        "en": "Scientific research presentation, authorized by the backend for this assessment.",
        "ar-EG": "عرض علمي بحثي، مصرّح بيه من الباك إند للتقييم ده.",
    },
    "patient.science.score_title": {
        "en": "Calibrated research score",
        "ar-EG": "الدرجة البحثية المعايَرة",
    },
    "patient.science.not_a_probability": {
        "en": "A zero-to-one research value. It is not a probability, a risk band, a diagnosis or a personal risk percentage.",
        "ar-EG": "قيمة بحثية من صفر لواحد. مش احتمال ولا فئة خطورة ولا تشخيص ولا نسبة خطورة شخصية.",
    },
    "patient.science.overall_title": {
        "en": "Overall explanation",
        "ar-EG": "الشرح العام",
    },
    "patient.science.contributor": {"en": "Feature", "ar-EG": "العنصر"},
    "patient.science.direction": {"en": "Direction", "ar-EG": "الاتجاه"},
    "patient.science.rank": {"en": "Rank", "ar-EG": "الترتيب"},
    "patient.science.attribution_boundary": {
        "en": "Direction is relative to the model reference background. It is a model direction, not a medical direction.",
        "ar-EG": "الاتجاه نسبةً لمرجع الموديل. ده اتجاه الموديل، مش اتجاه طبي.",
    },
    "patient.science.limitations_title": {
        "en": "Scientific limitations",
        "ar-EG": "الحدود العلمية",
    },
    "patient.science.cards_title": {
        "en": "The five features",
        "ar-EG": "العناصر الخمسة",
    },
    "patient.science.cards_lead": {
        "en": "All five cards come from the backend document: your value, what the feature means, the medical relevance, and the model's relative contribution.",
        "ar-EG": "كل الخمس كروت جاية من مستند الباك إند: قيمتك، ومعنى العنصر، والأهمية الطبية، وإسهام الموديل النسبي.",
    },
    "patient.science.submitted_title": {"en": "Submitted value", "ar-EG": "القيمة المقدَّمة"},
    "patient.science.state": {"en": "State", "ar-EG": "الحالة"},
    "patient.science.display": {"en": "Display", "ar-EG": "المعروض"},
    "patient.science.value": {"en": "Value", "ar-EG": "القيمة"},
    "patient.science.unit": {"en": "Unit", "ar-EG": "الوحدة"},
    "patient.science.verified_category": {"en": "Verified category", "ar-EG": "الفئة المتحققة"},
    "patient.science.missing_reason": {"en": "Missing reason", "ar-EG": "سبب الغياب"},
    "patient.science.provenance": {"en": "Provenance", "ar-EG": "المصدر"},
    "patient.science.medical_relevance": {"en": "Medical meaning", "ar-EG": "المعنى الطبي"},
    "patient.science.body_relevance": {
        "en": "Cardiovascular relevance",
        "ar-EG": "الأهمية للقلب والأوعية",
    },
    "patient.science.contribution": {
        "en": "Model contribution",
        "ar-EG": "إسهام الموديل",
    },
    "patient.science.card_limitations": {"en": "Limitations", "ar-EG": "حدود"},
    "patient.science.references": {"en": "Knowledge references", "ar-EG": "مراجع المعرفة"},
    "patient.science.lime_title": {"en": "LIME availability", "ar-EG": "توافر LIME"},
    "patient.science.provenance_title": {
        "en": "Source and provenance",
        "ar-EG": "المصدر والإثبات",
    },
    "patient.science.review_title": {"en": "Doctor review", "ar-EG": "مراجعة الطبيب"},
    "patient.science.refused_banner": {
        "en": "No scientific presentation is shown for this assessment.",
        "ar-EG": "مفيش عرض علمي معروض للتقييم ده.",
    },
    "patient.science.no_fallback": {
        "en": "Nothing is substituted in its place: no fixture, no cached value and no last-known score is displayed.",
        "ar-EG": "ومفيش أي حاجة بتتعرض بدالها: لا فيكستشر ولا قيمة مخزّنة ولا آخر درجة معروفة.",
    },
    "patient.science.refusal.not_served": {
        "en": "The backend does not serve this route yet.",
        "ar-EG": "الباك إند لسه مش بيقدّم المسار ده.",
    },
    "patient.science.refusal.unauthenticated": {
        "en": "The session is not valid. Sign in again; nothing was retried automatically.",
        "ar-EG": "الجلسة غير صالحة. سجّل الدخول تاني؛ ومفيش حاجة اتعادت تلقائيًا.",
    },
    "patient.science.refusal.forbidden": {
        "en": "The backend refused this presentation for this session.",
        "ar-EG": "الباك إند رفض العرض ده للجلسة الحالية.",
    },
    "patient.science.refusal.not_found": {
        "en": "The backend reported no such assessment for this session, and the client does not guess what it was.",
        "ar-EG": "الباك إند قال إن مفيش تقييم بالرقم ده للجلسة الحالية، والعميل مش بيخمّن إيه هو.",
    },
    "patient.science.refusal.upstream_unavailable": {
        "en": "The backend could not be reached or returned a server error. No scientific content is shown.",
        "ar-EG": "تعذّر الوصول للباك إند أو رجّع خطأ سيرفر. ومفيش أي محتوى علمي معروض.",
    },
    "patient.science.refusal.malformed_json": {
        "en": "The backend answered with something that is not a JSON document. The client refuses it rather than interpreting a fragment.",
        "ar-EG": "الباك إند رد بحاجة مش مستند JSON. والعميل بيرفضها بدل ما يفسّر جزء ناقص.",
    },
    "patient.science.refusal.unknown_schema_version": {
        "en": "The document declares a patient-science version this client does not implement. It is refused, not guessed.",
        "ar-EG": "المستند بيدّعي إصدار علوم مريض العميل ده مش بينفّذه. فبيترفض، مش بيتخمّن.",
    },
    "patient.science.refusal.schema_invalid": {
        "en": "The document did not satisfy the pinned IBEE-R2 patient schema, so none of it is displayed.",
        "ar-EG": "المستند ما طابقش سكيما IBEE-R2 المثبّتة للمريض، فمفيش أي جزء منه بيتعرض.",
    },
    "patient.science.refusal.not_an_object": {
        "en": "The backend returned a value that is not a presentation document.",
        "ar-EG": "الباك إند رجّع قيمة مش مستند عرض.",
    },
    "patient.science.refusal.unexpected_presentation": {
        "en": "The document is not one of the two permitted patient shapes.",
        "ar-EG": "المستند مش واحد من الشكلين المسموحين للمريض.",
    },
    "patient.science.refusal.generic": {
        "en": "The response was refused.",
        "ar-EG": "الاستجابة اترفضت.",
    },

    "connected.nav_messages": {"en": "Messages", "ar-EG": "الرسائل"},
    "connected.nav_notifications": {"en": "Notifications", "ar-EG": "الإشعارات"},
    "connected.nav_history": {"en": "History", "ar-EG": "السجل"},
    "connected.nav_patients": {"en": "Assigned patients", "ar-EG": "المرضى المسندين"},
    "connected.nav_review_queue": {"en": "Review queue", "ar-EG": "قائمة المراجعة"},
    "connected.nav_scientific": {"en": "Scientific read", "ar-EG": "القراءة العلمية"},
    "connected.nav_enrolment": {"en": "Visits & invitations", "ar-EG": "الزيارات والدعوات"},
    "connected.nav_account": {"en": "Account & sessions", "ar-EG": "الحساب والجلسات"},
    "connected.nav_admin": {"en": "Doctor provisioning", "ar-EG": "إنشاء حسابات الأطباء"},
    "connected.patient.title": {"en": "Your assessments", "ar-EG": "التقييمات بتاعتك"},
    "connected.patient.lead": {
        "en": "Everything on this page is the backend's answer for your own session.",
        "ar-EG": "كل حاجة في الصفحة دي هي رد الباك إند على جلستك أنت.",
    },
    "connected.patient.no_assessments": {
        "en": "No assessment is recorded for this patient yet. Complete the profile and submit the five-field panel.",
        "ar-EG": "مفيش تقييم مسجل للمريض ده لسه. اكمل الملف الصحي وابعت الخمس خانات.",
    },
    "connected.patient.next_waiting": {
        "en": "The assessment is being processed. You can come back to this page; polling is bounded and never hides a failure.",
        "ar-EG": "التقييم بيتعالج. تقدر ترجع للصفحة دي؛ المتابعة محدودة ومش بتخفي أي فشل.",
    },
    "connected.patient.next_review": {
        "en": "Waiting for your doctor's review. A pending review is not an accepted result.",
        "ar-EG": "مستنيين مراجعة الدكتور. المراجعة المعلّقة مش نتيجة مقبولة.",
    },
    "connected.patient.next_unavailable": {
        "en": "The scientific path did not produce a result for this assessment. No score is shown, and none is estimated.",
        "ar-EG": "المسار العلمي ما انتجش نتيجة للتقييم ده. مفيش درجة معروضة، ومفيش درجة متقدّرة.",
    },
    "connected.patient.next_unknown": {
        "en": "This state is reported exactly as the backend reports it.",
        "ar-EG": "الحالة دي معروضة زي ما الباك إند بيقولها بالظبط.",
    },
    "connected.patient.status_only_reason": {
        "en": "The served patient projection is status-only by contract: research_output is null for every patient response.",
        "ar-EG": "نسخة المريض المقدَّمة حالة فقط حسب العقد: research_output دايمًا null في أي رد للمريض.",
    },
    "connected.patient.presentation_unverified": {
        "en": "A patient presentation arrived without a verified evidence class, so nothing scientific is shown.",
        "ar-EG": "وصلت نسخة للمريض من غير فئة دليل متحقق منها، فمفيش أي محتوى علمي معروض.",
    },
    "connected.profile.title": {"en": "Health profile", "ar-EG": "الملف الصحي"},
    "connected.profile.lead": {
        "en": "The five-field panel is stored as a versioned profile. A new version supersedes the previous one.",
        "ar-EG": "الخمس خانات بتتخزن كملف صحي بإصدارات. الإصدار الجديد بيحل محل اللي قبله.",
    },
    "connected.profile.save": {"en": "Save a new profile version", "ar-EG": "احفظ إصدار جديد للملف"},
    "connected.profile.saved": {"en": "Profile version saved.", "ar-EG": "إصدار الملف اتحفظ."},
    "connected.profile.version": {"en": "Version", "ar-EG": "الإصدار"},
    "connected.profile.status": {"en": "Status", "ar-EG": "الحالة"},
    "connected.profile.digest": {"en": "profile_sha256", "ar-EG": "profile_sha256"},
    "connected.profile.incomplete": {
        "en": "The profile is incomplete. An assessment can only be created from a COMPLETE profile.",
        "ar-EG": "الملف الصحي غير مكتمل. التقييم بيتعمل بس من ملف مكتمل (COMPLETE).",
    },
    "connected.assessment.title": {"en": "New manual assessment", "ar-EG": "تقييم يدوي جديد"},
    "connected.assessment.lead": {
        "en": "This submits the served manual assessment: your stored profile's five values, an assignment, and the pinned panel identity.",
        "ar-EG": "ده بيبعت التقييم اليدوي المقدَّم: خمس قيم من ملفك المحفوظ، والإسناد، وهوية اللوحة المثبتة.",
    },
    "connected.assessment.submit": {"en": "Submit assessment", "ar-EG": "ابعت التقييم"},
    "connected.assessment.submitted": {"en": "Assessment submitted.", "ar-EG": "التقييم اتبعت."},
    "connected.assessment.no_assignment": {
        "en": "No active assignment is available, so no assessment can be submitted.",
        "ar-EG": "مفيش إسناد نشط، فما ينفعش نبعث تقييم.",
    },
    "connected.assessment.poll": {"en": "Check the lifecycle state", "ar-EG": "اتأكد من حالة الدورة"},
    "connected.assessment.polling": {"en": "Checking the lifecycle state…", "ar-EG": "بنتأكد من حالة الدورة…"},
    "connected.assessment.still_running": {
        "en": "The backend still reports a non-terminal state. Nothing is assumed.",
        "ar-EG": "الباك إند لسه بيقول حالة غير نهائية. مش بنفترض حاجة.",
    },
    "connected.assessment.terminal": {"en": "The lifecycle reached a terminal state.", "ar-EG": "الدورة وصلت لحالة نهائية."},
    "connected.assessment.ocr_blocked": {
        "en": "OCR-confirmed inference is refused by scope (403 ocr_inference_not_authorized). Manual input is the only served mode.",
        "ar-EG": "الاستنتاج من OCR مرفوض بالنطاق (403 ocr_inference_not_authorized). الإدخال اليدوي هو الوضع المتاح الوحيد.",
    },
    "connected.documents.title": {"en": "Reports and OCR", "ar-EG": "التقارير و OCR"},
    "connected.documents.lead": {
        "en": "Upload one bounded demo template, extract it, and confirm the five values. The confirmations are yours to correct before anything is submitted.",
        "ar-EG": "ارفع قالب تجريبي واحد بالحدود المسموحة، استخرج منه القيم، وأكد الخمس قيم. التأكيد بتاعك وأنت تقدر تصححه قبل أي إرسال.",
    },
    "connected.documents.upload": {"en": "Upload a demo template", "ar-EG": "ارفع قالب تجريبي"},
    "connected.documents.file": {"en": "File (PDF, PNG or JPEG, at most 5 MiB)", "ar-EG": "ملف (PDF أو PNG أو JPEG، بحد أقصى 5 ميجا)"},
    "connected.documents.template": {"en": "Demo template", "ar-EG": "القالب التجريبي"},
    "connected.documents.uploaded": {"en": "Uploaded. The backend stored it.", "ar-EG": "اترفع. الباك إند خزّنه."},
    "connected.documents.upload_media": {
        "en": "Only PDF, PNG and JPEG are accepted, and only the fabricated demo templates are admitted by content.",
        "ar-EG": "المسموح PDF و PNG و JPEG بس، والمحتوى المقبول هو القوالب التجريبية المُصطنعة بس.",
    },
    "connected.documents.list": {"en": "Stored documents", "ar-EG": "المستندات المخزنة"},
    "connected.documents.none": {"en": "No document is stored yet.", "ar-EG": "مفيش مستند مخزن لسه."},
    "connected.documents.open": {"en": "Open", "ar-EG": "افتح"},
    "connected.documents.metadata": {"en": "Document metadata", "ar-EG": "بيانات المستند"},
    "connected.documents.download": {"en": "Download the original", "ar-EG": "نزّل الأصل"},
    "connected.documents.downloaded": {"en": "Original bytes loaded from the backend.", "ar-EG": "الأصل اتحمّل من الباك إند."},
    "connected.documents.extract": {"en": "Run extraction", "ar-EG": "شغّل الاستخراج"},
    "connected.documents.extracted": {"en": "Extraction finished. Review the fields before confirming.", "ar-EG": "الاستخراج خلص. راجع الخانات قبل التأكيد."},
    "connected.documents.extraction_none": {"en": "No extraction exists for this document yet.", "ar-EG": "مفيش استخراج للمستند ده لسه."},
    "connected.documents.unsupported_template": {
        "en": "The template is not supported for intake. The backend refuses it; nothing is guessed.",
        "ar-EG": "القالب ده غير مدعوم للاستقبال. الباك إند بيرفضه؛ مش بنخمّن حاجة.",
    },
    "connected.documents.needs_review": {
        "en": "At least one field needs a human decision before confirmation.",
        "ar-EG": "في خانة على الأقل محتاجة قرار بشري قبل التأكيد.",
    },
    "connected.documents.confirm": {"en": "Confirm the extracted values", "ar-EG": "أكد القيم المستخرجة"},
    "connected.documents.confirm_lead": {
        "en": "The extraction is a draft. Nothing is confirmed until you check these five values yourself.",
        "ar-EG": "الاستخراج مسودة. مفيش أي قيمة بتتأكد غير لما تراجع الخمس قيم بنفسك.",
    },
    "connected.documents.confirm_hint": {
        "en": "Leave the value empty and pick the reason it is missing.",
        "ar-EG": "سيب القيمة فاضية واختار سبب غيابها.",
    },
    "connected.documents.confirmed": {"en": "Values confirmed. The backend issued the confirmed digest.", "ar-EG": "القيم اتأكدت. الباك إند أصدر البصمة المؤكدة."},
    "connected.documents.field": {"en": "Field", "ar-EG": "الخانة"},
    "connected.documents.raw": {"en": "Raw text", "ar-EG": "النص الأصلي"},
    "connected.documents.value": {"en": "Value", "ar-EG": "القيمة"},
    "connected.documents.parse": {"en": "Parse state", "ar-EG": "حالة التحليل"},
    "connected.documents.confidence": {"en": "Confidence", "ar-EG": "الثقة"},
    "connected.documents.not_clinician_verified": {
        "en": "Confirmation means you checked the value. It is not clinician verification.",
        "ar-EG": "التأكيد معناه إنك راجعت القيمة. ده مش تحقق من طبيب.",
    },
    "connected.documents.ocr_not_inference": {
        "en": "Extraction reads a report. It never feeds inference: that step is refused by scope.",
        "ar-EG": "الاستخراج بيقرأ تقرير. مش بيغذي الاستنتاج: الخطوة دي مرفوضة بالنطاق.",
    },
    "connected.doctor.patients": {"en": "Assigned patients", "ar-EG": "المرضى المسندين"},
    "connected.doctor.patients_lead": {
        "en": "Only patients with a live assignment to this doctor are listed.",
        "ar-EG": "بيظهر بس المرضى اللي ليهم إسناد نشط للدكتور ده.",
    },
    "connected.doctor.no_patients": {
        "en": "No active assignment. Create a verified visit and an invitation, then have the patient register.",
        "ar-EG": "مفيش إسناد نشط. اعمل زيارة موثقة ودعوة، وبعدين المريض يسجل.",
    },
    "connected.doctor.queue": {"en": "Review queue", "ar-EG": "قائمة المراجعة"},
    "connected.doctor.queue_lead": {
        "en": "Assessments that reached a reviewable state, newest first, for the selected assignment.",
        "ar-EG": "التقييمات اللي وصلت لحالة قابلة للمراجعة، الأحدث الأول، للإسناد المختار.",
    },
    "connected.doctor.queue_empty": {"en": "Nothing is waiting for review.", "ar-EG": "مفيش حاجة مستنية مراجعة."},
    "connected.doctor.open": {"en": "Open the assessment", "ar-EG": "افتح التقييم"},
    "connected.doctor.review_title": {"en": "Record a review decision", "ar-EG": "سجّل قرار المراجعة"},
    "connected.doctor.review_lead": {
        "en": "This records the decision on the backend with the review state and version you were shown.",
        "ar-EG": "ده بيسجل القرار على الباك إند بحالة وإصدار المراجعة اللي اتعرّضت لك.",
    },
    "connected.doctor.decision": {"en": "Decision", "ar-EG": "القرار"},
    "connected.doctor.reason": {"en": "Reason code (from the served vocabulary)", "ar-EG": "كود السبب (من المفردات المقدَّمة)"},
    "connected.doctor.rationale": {"en": "Rationale (required, at most 500 characters)", "ar-EG": "التبرير (مطلوب، 500 حرف كحد أقصى)"},
    "connected.doctor.submit_review": {"en": "Record the decision", "ar-EG": "سجّل القرار"},
    "connected.doctor.review_recorded": {"en": "The backend recorded the decision.", "ar-EG": "الباك إند سجّل القرار."},
    "connected.doctor.review_conflict": {
        "en": "Someone changed this review first. Reload the assessment; your decision was not applied.",
        "ar-EG": "حد غيّر المراجعة دي قبلك. حمّل التقييم من جديد؛ قرارك ما اتطبقش.",
    },
    "connected.doctor.follow_up_title": {"en": "Educational follow-up", "ar-EG": "متابعة تعليمية"},
    "connected.doctor.follow_up_lead": {
        "en": "The note and the prescription come from the served educational vocabulary. No treatment is prescribed.",
        "ar-EG": "الملاحظة والوصفة من المفردات التعليمية المقدَّمة. مفيش علاج بيتوصف.",
    },
    "connected.doctor.note": {"en": "Note (at most 2000 characters)", "ar-EG": "الملاحظة (2000 حرف كحد أقصى)"},
    "connected.doctor.prescription": {"en": "Educational items (1–3)", "ar-EG": "عناصر تعليمية (1–3)"},
    "connected.doctor.send_follow_up": {"en": "Send the follow-up", "ar-EG": "ابعت المتابعة"},
    "connected.doctor.follow_up_sent": {"en": "The follow-up was recorded and the patient was notified.", "ar-EG": "المتابعة اتسجلت وتم إشعار المريض."},
    "connected.doctor.needs_review_first": {
        "en": "A follow-up needs a recorded review for this assessment.",
        "ar-EG": "المتابعة محتاجة مراجعة مسجلة للتقييم ده.",
    },
    "connected.scientific.title": {"en": "Scientific read (authorized)", "ar-EG": "القراءة العلمية (بعد التصريح)"},
    "connected.scientific.lead": {
        "en": "This is the backend's authorized scientific read for one assessment. It is fetched once for both languages.",
        "ar-EG": "دي القراءة العلمية المصرّح بها من الباك إند لتقييم واحد. بتتجاب مرة واحدة للغتين.",
    },
    "connected.scientific.withheld": {
        "en": "The scientific presentation is withheld. research_output is null, which means \u201cnot authorized to present one here\u201d, not \u201cno result exists\u201d.",
        "ar-EG": "العرض العلمي محجوب. research_output = null، ومعناها \u00abمش مصرّح بعرض نتيجة هنا\u00bb، مش \u00abمفيش نتيجة\u00bb.",
    },
    "connected.scientific.withheld_no_payload": {
        "en": "The scientific presentation is withheld because the backend served no scientific payload for this case (evidence_basis = no_scientific_payload). Nothing is shown in its place.",
        "ar-EG": "العرض العلمي محجوب لأن الباك إند ما قدّمش أي محتوى علمي للحالة دي (evidence_basis = no_scientific_payload). ومفيش أي حاجة بتتعرض بدالها.",
    },
    "connected.scientific.withheld_unverified": {
        "en": "A result exists but its provenance is unverified, so the presentation is withheld and no explanation is rendered.",
        "ar-EG": "في نتيجة موجودة بس مصدرها غير متحقق منه، فالعرض محجوب ومفيش شرح معروض.",
    },
    "connected.scientific.fabricated_warning": {
        "en": "The backend declares these values are fabricated test science. They are shown as such and are not a patient result.",
        "ar-EG": "الباك إند بيقول إن القيم دي علم اختباري مُصطنع. بتتعرض على كده ومش نتيجة مريض.",
    },
    "connected.scientific.genuine": {
        "en": "The backend declares a verified educational inference for this assessment.",
        "ar-EG": "الباك إند بيصرّح باستنتاج تعليمي متحقق منه للتقييم ده.",
    },
    "connected.scientific.unknown_provenance": {
        "en": "values_are_fabricated is null: the provenance is unknown. The screen does not decide either way.",
        "ar-EG": "values_are_fabricated = null: المصدر غير معروف. الشاشة مش بتقرر في أي اتجاه.",
    },
    "connected.scientific.language_cached": {
        "en": "Both languages came from one response. Switching language issues no request.",
        "ar-EG": "اللغتين جم من رد واحد. تغيير اللغة مش بيبعت أي طلب.",
    },
    "connected.enrolment.title": {"en": "Verified visits and invitations", "ar-EG": "الزيارات الموثقة والدعوات"},
    "connected.enrolment.lead": {
        "en": "A visit is attested for a synthetic demo identifier; the invitation's access code is returned exactly once.",
        "ar-EG": "الزيارة بتتوثق لمعرّف تجريبي مُصطنع؛ كود الدخول للدعوة بيرجع مرة واحدة بس.",
    },
    "connected.enrolment.visit_ref": {"en": "Visit reference", "ar-EG": "مرجع الزيارة"},
    "connected.enrolment.identifier": {"en": "Synthetic demo identifier", "ar-EG": "معرّف تجريبي مُصطنع"},
    "connected.enrolment.identifier_help": {"en": "The demo grammar DEMO-ID-123 (3–6 digits) only.", "ar-EG": "صيغة العرض DEMO-ID-123 (من 3 لـ 6 أرقام) بس."},
    "connected.enrolment.visit_at": {"en": "Visit date and time (UTC)", "ar-EG": "تاريخ ووقت الزيارة (UTC)"},
    "connected.enrolment.attestation": {"en": "Attestation", "ar-EG": "الإقرار"},
    "connected.enrolment.create_visit": {"en": "Attest the visit", "ar-EG": "وثّق الزيارة"},
    "connected.enrolment.visit_created": {"en": "The visit was attested.", "ar-EG": "الزيارة اتوثقت."},
    "connected.enrolment.create_invitation": {"en": "Issue an invitation", "ar-EG": "أصدر دعوة"},
    "connected.enrolment.access_code": {"en": "Access code (shown once)", "ar-EG": "كود الدخول (بيظهر مرة واحدة)"},
    "connected.enrolment.code_warning": {
        "en": "Copy the code now. The backend will not return it again, and this session does not keep it after you leave the page.",
        "ar-EG": "انسخ الكود دلوقتي. الباك إند مش هيرجّعه تاني، والجلسة دي مش بتحفظه بعد ما تسيب الصفحة.",
    },
    "connected.enrolment.register_section": {"en": "Patient registration", "ar-EG": "تسجيل مريض"},
    "connected.enrolment.register_lead": {
        "en": "A new patient registers with an invitation code, a synthetic identifier, and a password that meets the served policy.",
        "ar-EG": "المريض الجديد بيسجل بكود دعوة، ومعرّف مُصطنع، وكلمة سر مطابقة للسياسة المقدَّمة.",
    },
    "connected.enrolment.link_section": {"en": "Attach an existing patient", "ar-EG": "ربط مريض موجود"},
    "connected.enrolment.consent": {"en": "I acknowledge the synthetic-demonstration consent", "ar-EG": "أقر بموافقة العرض التوضيحي المُصطنع"},
    "connected.enrolment.registered": {"en": "Registered. The session is now signed in.", "ar-EG": "تم التسجيل. الجلسة بقت مسجلة."},
    "connected.enrolment.linked": {"en": "The assignment was created.", "ar-EG": "الإسناد اتعمل."},
    "connected.admin.title": {"en": "Doctor provisioning", "ar-EG": "إنشاء حسابات الأطباء"},
    "connected.admin.lead": {
        "en": "An existing administrator creates a doctor account. The backend returns a one-time temporary secret; this dashboard never stores or re-displays it.",
        "ar-EG": "مسؤول موجود بيعمل حساب دكتور. الباك إند بيرجّع سر مؤقت مرة واحدة؛ اللوحة دي مش بتحفظه ولا بتعيد عرضه.",
    },
    "connected.admin.display_name": {"en": "Display name", "ar-EG": "الاسم المعروض"},
    "connected.admin.create": {"en": "Create the doctor account", "ar-EG": "اعمل حساب الدكتور"},
    "connected.admin.created": {"en": "The account was created.", "ar-EG": "الحساب اتعمل."},
    "connected.admin.email_domain": {
        "en": "Only the synthetic domain the deployment accepts is allowed; real contact details are refused by the backend.",
        "ar-EG": "مسموح بس بالنطاق المُصطنع اللي النشر بيقبله؛ بيانات تواصل حقيقية بيرفضها الباك إند.",
    },
    "connected.account.title": {"en": "Account and sessions", "ar-EG": "الحساب والجلسات"},
    "connected.account.lead": {"en": "Your own account and your own sessions only.", "ar-EG": "حسابك أنت وجلساتك أنت بس."},
    "connected.account.user": {"en": "User", "ar-EG": "المستخدم"},
    "connected.account.role": {"en": "Role", "ar-EG": "الدور"},
    "connected.account.email": {"en": "Email", "ar-EG": "الإيميل"},
    "connected.account.expires": {"en": "Session expires", "ar-EG": "انتهاء الجلسة"},
    "connected.messages.title": {"en": "Messages", "ar-EG": "الرسائل"},
    "connected.messages.lead": {"en": "Follow-up notes from your doctor, with their educational prescription.", "ar-EG": "ملاحظات المتابعة من الدكتور، ومعاها الوصفة التعليمية."},
    "connected.messages.none": {"en": "No message yet.", "ar-EG": "مفيش رسائل لسه."},
    "connected.messages.prescription": {"en": "Educational prescription", "ar-EG": "الوصفة التعليمية"},
    "connected.notifications.title": {"en": "Notifications", "ar-EG": "الإشعارات"},
    "connected.notifications.lead": {
        "en": "In-app notifications for this account. Doctor-to-patient delivery beyond this inbox is BLOCKED-AI.",
        "ar-EG": "إشعارات داخل التطبيق للحساب ده. توصيل الإشعارات من الدكتور للمريض خارج الصندوق ده متوقف (BLOCKED-AI).",
    },
    "connected.notifications.none": {"en": "No notification.", "ar-EG": "مفيش إشعار."},
    "connected.notifications.mark_read": {"en": "Mark as read", "ar-EG": "علّمه كمقروء"},
    "connected.notifications.read_at": {"en": "Read at", "ar-EG": "اتقري في"},
    "connected.notifications.version_conflict": {
        "en": "The notification changed first. Reload the list; nothing was overwritten.",
        "ar-EG": "الإشعار اتغير قبلك. حمّل القائمة من جديد؛ مفيش حاجة اتكتبت فوق.",
    },
    "connected.notifications.marked": {"en": "Marked as read.", "ar-EG": "اتعلّم كمقروء."},
    "connected.history.title": {"en": "History", "ar-EG": "السجل"},
    "connected.history.lead": {"en": "The durable timeline the backend returns for this scope.", "ar-EG": "الخط الزمني الدائم اللي الباك إند بيرجّعه للنطاق ده."},
    "connected.history.none": {"en": "Nothing recorded yet.", "ar-EG": "مفيش حاجة متسجلة لسه."},
    "connected.capability.title": {"en": "What this build can actually do", "ar-EG": "اللي البناء ده يقدر يعمله فعلاً"},
    "connected.capability.lead": {
        "en": "Every row is read from the capability inventory and the transport's own answer. Nothing here is aspirational.",
        "ar-EG": "كل سطر بيتقري من جرد القدرات ومن رد النقل نفسه. مفيش حاجة هنا أمنيات.",
    },
    "connected.capability.state": {"en": "State", "ar-EG": "الحالة"},
    "connected.capability.reason": {"en": "Why", "ar-EG": "السبب"},
    "connected.capability.unavailable": {"en": "Not available in this build", "ar-EG": "مش متاح في البناء ده"},
    "connected.pending.title": {"en": "Pending backend work", "ar-EG": "شغل الباك إند المعلّق"},
    "connected.pending.lead": {
        "en": "These are named dependencies, not hidden gaps. Each one belongs to a different owner.",
        "ar-EG": "دي تبعيات مسمّاة، مش فجوات مخفية. كل واحدة تابعة لجهة مختلفة.",
    },
    "connected.demo_switch_hint": {
        "en": "Switch to the demonstration to inspect the pinned IBEE fixtures and the proposed Patient B design study.",
        "ar-EG": "حوّل للعرض التوضيحي عشان تشوف بيانات IBEE المثبتة ودراسة تصميم المريض B المقترحة.",
    },
    "connected.patient_b.note": {
        "en": "The proposed Patient B screen remains a design study in the demonstration mode. No route serves it, and no patient or doctor session can open it.",
        "ar-EG": "شاشة المريض B المقترحة لسه دراسة تصميم في وضع العرض. مفيش مسار بيقدمها، ومفيش جلسة مريض أو دكتور تقدر تفتحها.",
    },

}

# Keys intentionally present but only used by documentation or reserved for the
# React/Flutter handoff. They are excluded from the "every key is rendered"
# test so the catalog can stay ahead of the UI without failing builds.
RESERVED_KEYS: Final[frozenset[str]] = frozenset(
    {
        "app.direction_label",
        "app.read_only_tag",
        "common.loading",
        "common.requires_backend",
        "patient.panel.substitution_blocked",
        "patient.documents.template_unsupported",
        "patient.messages.durable_history_note",
        "doctor.review.state_after",
        "doctor.scientific.calibration_prevalence",
        "doctor.scientific.calibration_fit_scope",
        "doctor.scientific.binding",
        "doctor.scientific.contract_version",
        "design.not_patient_app",
        "evidence.languages",
        "design.value_numeric",
        "design.value_code",
        "design.magnitude_note",
    }
)


def message(key: str, language: str, **kwargs: object) -> str:
    """Return one UI string, formatted with ``kwargs`` when supplied."""
    try:
        entry = MESSAGES[key]
    except KeyError as exc:  # pragma: no cover - guarded by the catalog test
        raise KeyError(f"unknown UI message key: {key}") from exc
    if language not in LANGUAGES:
        raise ValueError(f"unsupported language: {language}")
    text = entry[language]
    if kwargs:
        return text.format(**kwargs)
    if "{" in text:
        # A template rendered without its arguments would show a literal brace in
        # the UI, so fail loudly instead of shipping broken copy.
        missing = sorted({part.split("}")[0] for part in text.split("{")[1:]})
        raise KeyError(f"UI message {key!r} needs placeholders: {', '.join(missing)}")
    return text


def has_key(key: str) -> bool:
    return key in MESSAGES


def keys() -> tuple[str, ...]:
    return tuple(sorted(MESSAGES))


def direction(language: str) -> str:
    return DIRECTION_BY_LANGUAGE[language]
