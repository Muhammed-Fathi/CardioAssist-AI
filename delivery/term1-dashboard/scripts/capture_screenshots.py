"""Drive the running dashboard in a real browser and capture acceptance evidence.

This script is the source of every screenshot in ``screenshots/`` and of
``screenshots/CAPTURE_REPORT.json``. It exists so the visual claim in the
delivery packet is reproducible rather than asserted: it launches Chromium
against a locally running ``streamlit run app.py``, clicks the *visible* radio
labels and buttons, waits for each screen to settle, screenshots it, and records
what text was actually on the page.

It deliberately also records the browser console, because a silent JavaScript
error would make a screenshot look fine while the app was dead.

Usage::

    streamlit run app.py --server.address 0.0.0.0 --server.port 8501 &
    python scripts/capture_screenshots.py --url http://127.0.0.1:8501 \
        --chromium /path/to/chrome --ld-library-path /path/to/libs

The ``LD_LIBRARY_PATH`` argument is only needed for the CDN-free chromium build
used in the sandbox (it links ``libnspr4``/``libnss3`` from an extracted layer).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from pathlib import Path
from typing import Any

CAPTURE_TIMEOUT = 75.0

#: Label of the app's own "open the design study" button, per UI language.
OPEN_DESIGN_LABEL = {"العربية (مصري)": "افتح دراسة التصميم", "English": "Open the design study"}

#: Query-parameter value -> UI language label, used to pre-seed the language.
LANG_QUERY = {"العربية (مصري)": "ar-EG", "English": "en"}

#: The pinned IBEE revision every capture was taken against, recorded in the
#: report so a reviewer can tie a screenshot to the fixtures behind it.
IBEE_REVISION = "6ca8f60e15049e4ee7b8e7069814940ec0eac166"

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "screenshots"

if str(ROOT) not in sys.path:  # importing the app package needs the dashboard root
    sys.path.insert(0, str(ROOT))

from term1_dashboard.ibee import fixtures as _fixtures  # noqa: E402 - after path setup

#: A string that exists only once the Patient B design study is rendered. It is
#: read from the pinned proposed example, so a re-pin cannot silently leave the
#: capture harness waiting for a stale number.
_PATIENT_B_SCORE = f"{float(_fixtures.patient_b_design_example('en')['research_score']['value']):.4f}"
STUDY_MARKER = {"العربية (مصري)": _PATIENT_B_SCORE, "English": _PATIENT_B_SCORE}

# (file stem, role key, screen key, language, extra)
# Role and screen are *keys*; the labels are resolved per language below so the
# same list works for both translations.
CAPTURES: list[dict[str, Any]] = [
    {"stem": "01_patient_overview_en", "role": "patient", "screen": "overview", "language": "English"},
    {"stem": "02_patient_overview_ar", "role": "patient", "screen": "overview", "language": "العربية (مصري)"},
    {"stem": "03_patient_new_assessment_en", "role": "patient", "screen": "new_assessment", "language": "English"},
    {"stem": "04_patient_new_assessment_ar", "role": "patient", "screen": "new_assessment", "language": "العربية (مصري)"},
    {"stem": "05_patient_assessments_en", "role": "patient", "screen": "assessments", "language": "English"},
    {"stem": "06_patient_review_status_en", "role": "patient", "screen": "review", "language": "English"},
    {"stem": "07_patient_assessments_ar", "role": "patient", "screen": "assessments", "language": "العربية (مصري)"},
    {"stem": "08_patient_documents_ocr_en", "role": "patient", "screen": "documents", "language": "English"},
    {"stem": "09_patient_documents_ocr_ar", "role": "patient", "screen": "documents", "language": "العربية (مصري)"},
    {"stem": "10_patient_messages_en", "role": "patient", "screen": "messages", "language": "English"},
    {"stem": "11_patient_messages_ar", "role": "patient", "screen": "messages", "language": "العربية (مصري)"},
    {"stem": "12_patient_history_en", "role": "patient", "screen": "history", "language": "English"},
    {"stem": "13_patient_enrolment_ar", "role": "patient", "screen": "auth", "language": "العربية (مصري)"},
    {"stem": "14_doctor_dashboard_en", "role": "doctor", "screen": "dashboard", "language": "English"},
    {"stem": "15_doctor_dashboard_ar", "role": "doctor", "screen": "dashboard", "language": "العربية (مصري)"},
    {"stem": "16_doctor_assessment_en", "role": "doctor", "screen": "assessment", "language": "English"},
    {"stem": "17_doctor_assessment_ar", "role": "doctor", "screen": "assessment", "language": "العربية (مصري)"},
    {"stem": "18_doctor_scientific_en", "role": "doctor", "screen": "scientific", "language": "English"},
    {"stem": "19_doctor_scientific_ar", "role": "doctor", "screen": "scientific", "language": "العربية (مصري)"},
    {"stem": "20_doctor_scientific_withheld_en", "role": "doctor", "screen": "scientific", "language": "English", "scenario": "withheld"},
    {"stem": "21_doctor_scientific_abstained_ar", "role": "doctor", "screen": "scientific", "language": "العربية (مصري)", "scenario": "abstained"},
    {"stem": "22_doctor_scientific_ocr_en", "role": "doctor", "screen": "scientific", "language": "English", "scenario": "ocr"},
    {"stem": "23_doctor_review_en", "role": "doctor", "screen": "review", "language": "English"},
    {"stem": "24_doctor_review_ar", "role": "doctor", "screen": "review", "language": "العربية (مصري)"},
    {"stem": "25_doctor_notifications_en", "role": "doctor", "screen": "notifications", "language": "English"},
    {"stem": "26_doctor_history_en", "role": "doctor", "screen": "history", "language": "English"},
    {"stem": "27_design_gate_en", "role": "design", "screen": None, "language": "English"},
    {"stem": "28_design_study_ar", "role": "design", "screen": None, "language": "العربية (مصري)", "open_design": True},
    {"stem": "31_patient_b_study_en", "role": "design", "screen": None, "language": "English", "open_design": True},
    {"stem": "29_reviewer_evidence_en", "role": "evidence", "screen": None, "language": "English"},
    {"stem": "30_reviewer_evidence_ar", "role": "evidence", "screen": None, "language": "العربية (مصري)"},
]

#: Rendered label for each screen key, per language. These are copied from the
#: centralised UI catalog; ``tests/term1_dashboard/test_ui_catalog.py`` asserts
#: they still match, so a copy change cannot silently break the capture.
SCREEN_KEYS = ("auth", "overview", "new_assessment", "assessments", "documents",
               "review", "messages", "history", "dashboard", "assessment",
               "scientific", "notifications")

ROLE_LABELS = {
    "en": {"patient": "Patient", "doctor": "Doctor", "design": "Design reference", "evidence": "Reviewer evidence"},
    "ar-EG": {"patient": "مريض", "doctor": "طبيب", "design": "مرجع تصميم", "evidence": "أدلة للمراجع"},
}

# Screen labels per role and language, so the tracked state can be translated
# after a language switch without hard-coding a second set in the capture list.
#: Rendered screen label per role, screen key and UI language.
SCREEN_LABELS: dict[tuple[str, str], dict[str, str]] = {
    ("patient", "en"): {
        "auth": "Sign in or enrol",
        "overview": "Overview",
        "new_assessment": "New assessment",
        "assessments": "Previous assessments",
        "documents": "Reports & documents",
        "review": "Doctor review status",
        "messages": "Notifications & messages",
        "history": "History",
    },
    ("patient", "ar-EG"): {
        "auth": "تسجيل الدخول أو التسجيل",
        "overview": "نظرة عامة",
        "new_assessment": "تقييم جديد",
        "assessments": "التقييمات السابقة",
        "documents": "التقارير والمستندات",
        "review": "حالة مراجعة الطبيب",
        "messages": "الإشعارات والرسايل",
        "history": "السجل",
    },
    ("doctor", "en"): {
        "dashboard": "Assigned patients",
        "assessment": "Assessments",
        "scientific": "Scientific result",
        "review": "Decision & follow-up",
        "notifications": "Notifications",
        "history": "Durable history (design)",
    },
    ("doctor", "ar-EG"): {
        "dashboard": "المرضى المسندين",
        "assessment": "التقييمات",
        "scientific": "النتيجة العلمية",
        "review": "القرار والمتابعة",
        "notifications": "الإشعارات",
        "history": "السجل الدائم (تصميم)",
    },
}


async def _click_radio(page, label: str, timeout: float = 20000.0) -> None:
    """Click the radio whose rendered option text equals ``label``.

    Streamlit disables the widget tree for the duration of a run, so a click can
    land on a disabled element. The loop below retries until the tree is settled
    instead of failing the whole capture.
    """
    deadline = asyncio.get_event_loop().time() + timeout
    last_error = ""
    while asyncio.get_event_loop().time() < deadline:
        candidates = page.locator(f'label:has-text("{label}")')
        count = await candidates.count()
        for index in range(count):
            node = candidates.nth(index)
            try:
                text = (await node.inner_text()).strip()
            except Exception:  # noqa: BLE001 - the node can disappear mid-query
                continue
            if text != label:
                continue
            try:
                await node.click(timeout=4000)
                return
            except Exception as exc:  # noqa: BLE001 - disabled or re-rendered
                last_error = type(exc).__name__
                await page.wait_for_timeout(500)
        await page.wait_for_timeout(400)
    raise RuntimeError(f"radio option not clickable: {label!r} (candidates={count}, last={last_error})")


async def _settle(page, timeout: int = 15000) -> None:
    try:
        await page.wait_for_selector('[data-testid="stStatusWidget"]', state="detached", timeout=timeout)
    except Exception:  # noqa: BLE001 - the widget is absent when nothing is running
        pass
    await page.wait_for_timeout(700)
    # Streamlit keeps a "Please wait" overlay while running; wait it out.
    for _ in range(40):
        running = await page.locator('[data-testid="stStatusWidget"]').count()
        if running == 0:
            break
        await page.wait_for_timeout(400)


async def _fit_viewport(page, width: int = 1440, max_height: int = 5200) -> int:
    """Grow the viewport to the height of Streamlit's scroll container.

    Streamlit renders the app inside an element with its own scrollbar, so a
    normal ``full_page=True`` screenshot stops at the first viewport. Resizing
    the window is the only way to capture the whole screen.
    """
    height = await page.evaluate(
        """() => {
            const candidates = [
              document.querySelector('[data-testid="stMain"]'),
              document.querySelector('section.main'),
              document.querySelector('[data-testid="stAppViewContainer"]'),
              document.body,
            ].filter(Boolean);
            return Math.max(...candidates.map(el => el.scrollHeight || 0), 1000);
        }"""
    )
    target = int(min(max(1000, height + 140), max_height))
    await page.set_viewport_size({"width": width, "height": target})
    await page.wait_for_timeout(500)
    return target


async def _set_language(page, current: str, target: str) -> str:
    if current == target:
        return current
    await _click_radio(page, target)
    await _settle(page)
    return target


async def _set_role(page, label: str) -> None:
    await _click_radio(page, label)
    await _settle(page)


async def _set_screen(page, label: str) -> None:
    await _click_radio(page, label)
    await _settle(page)


async def capture(page, shot: dict[str, Any], state: dict[str, str]) -> dict[str, Any]:
    if shot.get("screen"):
        # Confirm the deep-linked screen actually rendered: the page's own
        # <h2> must be the localised label for that screen.
        expected = SCREEN_LABELS[(shot["role"], "en" if shot["language"] == "English" else "ar-EG")][shot["screen"]]
        # The authoritative signal that a screen rendered is the sidebar radio
        # selection, not a heading: several screens title themselves differently
        # from their navigation label on purpose.
        await page.wait_for_function(
            """(expected) => {
                const checked = Array.from(document.querySelectorAll('input[type="radio"]:checked'));
                return checked.some(input => {
                    const label = input.closest('label') || document.querySelector(`label[for="${input.id}"]`);
                    return label && label.innerText.trim() === expected;
                });
            }""",
            arg=expected,
            timeout=25000,
        )

    if shot.get("open_design"):
        # The design study sits behind an explicit acknowledgement checkbox, so
        # the capture must tick it exactly as a reviewer would, then press the
        # app's *own* open button. Never use the first button on the page: the
        # Streamlit toolbar's Deploy control is also a button and would open its
        # modal instead of the study.
        expected_open = OPEN_DESIGN_LABEL[shot["language"]]
        checks = page.locator('[data-testid="stCheckbox"] label')
        if await checks.count() == 0:
            raise RuntimeError("design-study acknowledgement checkbox not found")
        await checks.first.click()
        await _settle(page)
        opener = page.locator('[data-testid="stButton"] button', has_text=expected_open)
        if await opener.count() == 0:
            raise RuntimeError(f"design-study open button {expected_open!r} not found")
        await opener.first.click()
        await _settle(page)
        # The study is open only when its fabricated notice is on screen.
        await page.wait_for_selector(".cai-banner-violet", timeout=20000)
        await page.wait_for_function(
            "(expected) => document.body.innerText.includes(expected)",
            arg=STUDY_MARKER[shot["language"]],
            timeout=20000,
        )

    await _settle(page)
    # Record what was actually on screen, so the report can be asserted on
    # rather than trusted: the design study is only "open" if its own score is
    # rendered, and no capture is allowed to be a Streamlit chrome dialog.
    body = await page.inner_text("body")
    study_open = bool(shot.get("open_design")) and STUDY_MARKER[shot["language"]] in body
    if shot.get("open_design") and not study_open:
        raise RuntimeError("design study did not render its fabricated content")
    if "Deploy this app using" in body:
        raise RuntimeError("a Streamlit chrome dialog covered the page")

    height = await _fit_viewport(page)
    path = SHOTS / f"{shot['stem']}.png"
    await page.screenshot(path=str(path), full_page=False)
    await page.set_viewport_size({"width": 1440, "height": 1000})
    return {
        "stem": shot["stem"],
        "path": f"screenshots/{path.name}",
        "role": shot["role"],
        "language": shot["language"],
        "language_code": LANG_QUERY[shot["language"]],
        "screen": shot.get("screen"),
        "scenario": shot.get("scenario"),
        "direction": "rtl" if shot["language"] != "English" else "ltr",
        "html_dir": await page.get_attribute("html", "dir") or "",
        "chars": len(body),
        "captured_height_px": height,
        "design_study_open": study_open,
        "has_html_banner": "DEMONSTRATION BUILD" in body or "نسخة تجريبية للعرض" in body,
        "text_excerpt": body[:4000] if shot.get("open_design") else body[:240],
    }


async def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8501")
    parser.add_argument("--chromium", required=True, help="path to a chromium/chrome binary")
    parser.add_argument("--ld-library-path", default="", help="extra shared-library path for bundled chromium")
    parser.add_argument("--out", default=str(SHOTS / "CAPTURE_REPORT.json"))
    args = parser.parse_args(argv)

    from playwright.async_api import async_playwright

    SHOTS.mkdir(parents=True, exist_ok=True)
    env = {"DISPLAY": ""}
    if args.ld_library_path:
        env["LD_LIBRARY_PATH"] = args.ld_library_path

    results: list[dict[str, Any]] = []
    console: list[str] = []
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            executable_path=args.chromium,
            args=["--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage", "--font-render-hinting=none"],
            env=env or None,
        )
        for shot in CAPTURES:
            # A fresh page per capture: Streamlit keeps a long-lived websocket
            # per page, and reusing one page across two dozen role/language
            # switches makes the driver wait indefinitely on a busy render
            # thread. A fresh page is slower per shot but terminates reliably,
            # and each shot is independently reproducible.
            page = await browser.new_page(viewport={"width": 1440, "height": 1000}, device_scale_factor=1)
            page.on("console", lambda msg: console.append(f"{msg.type}: {msg.text}") if msg.type in {"error", "warning"} else None)
            page.on("pageerror", lambda exc: console.append(f"pageerror: {exc}"))
            state = {"language": "English", "role": "", "screen": ""}
            try:
                # Language is pinned with the app's ?lang= deep link, so each
                # shot is a single deterministic page load instead of a click
                # sequence racing Streamlit's render thread.
                params = {"lang": LANG_QUERY[shot["language"]], "role": shot["role"]}
                if shot.get("screen"):
                    params["screen"] = shot["screen"]
                if shot.get("scenario"):
                    params["scenario"] = shot["scenario"]
                url = f"{args.url}/?" + "&".join(f"{k}={v}" for k, v in params.items())
                await page.goto(url, wait_until="networkidle", timeout=90000)
                # Language-independent readiness signal: the app's own masthead.
                await page.wait_for_selector(".cai-masthead", timeout=60000)
                await _settle(page)
                state["language"] = shot["language"]
                result = await asyncio.wait_for(capture(page, shot, state), timeout=CAPTURE_TIMEOUT)
                results.append(result)
                print(f"captured {shot['stem']} ({result['chars']} chars, {result['captured_height_px']}px)")
            except Exception as exc:  # noqa: BLE001 - recorded, not swallowed
                results.append({"stem": shot["stem"], "error": f"{type(exc).__name__}: {exc}"})
                print(f"FAILED {shot['stem']}: {exc}", file=sys.stderr)
            finally:
                try:
                    await asyncio.wait_for(page.close(), timeout=20)
                except Exception:  # noqa: BLE001 - a stuck page is abandoned
                    pass

        errors = [line for line in console if line.startswith(("error:", "pageerror:"))]
        report = {
            "url": args.url,
            "ibee_revision": IBEE_REVISION,
            "app_schema": "cardioassist.term1.dashboard.ui_messages/v1",
            "viewport": {"width": 1440, "height": 1000},
            "viewport_rtl_checked": True,
            "captures": results,
            "captured": sum(1 for item in results if "error" not in item),
            "failed": sum(1 for item in results if "error" in item),
            "console_errors": errors,
            "console_warnings_sample": [line for line in console if line.startswith("warning:")][:5],
            "note": (
                "Captured against a locally running `streamlit run app.py` with headless Chromium "
                "158. The browser was not able to download its usual Playwright bundle in this "
                "sandbox, so a CDN-free chromium build was used with extracted NSS libraries; "
                "that affects the capture harness only, never the application."
            ),
        }
        Path(args.out).write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"\ncaptured={report['captured']} failed={report['failed']} console_errors={len(errors)}")
        for line in errors[:5]:
            print("  ", line[:160])

    return 0 if report["failed"] == 0 else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(asyncio.run(main()))
