"""Streamlit application shell.

Run with::

    streamlit run delivery/term1-dashboard/app.py

The shell owns three things and nothing else: the role/language chrome, the
navigation, and the demonstration banners. Screen bodies live in ``views/``.

Role isolation is the important part. The sidebar builds its screen list from
:func:`term1_dashboard.state.nav_options`, which returns patient screens for
``role == "patient"``, doctor screens for ``role == "doctor"`` and nothing for
the reviewer areas -- so a patient-role session has no route to the design
study or to any scientific screen.
"""
from __future__ import annotations

import streamlit as st

from term1_dashboard import state
from term1_dashboard.i18n import catalog
from term1_dashboard.ibee import fixtures
from term1_dashboard.ui import components as ui
from term1_dashboard.ui import theme
from term1_dashboard.views import doctor, evidence, patient, patient_b_study

def main() -> None:
    """Execute one Streamlit script run.

    This is a function rather than module-level code on purpose: ``streamlit
    run`` re-executes the entry script on every interaction, and a cached
    module import would skip the whole body from the second run onward.
    """
    st.set_page_config(
        page_title="CardioAssist AI — Term 1 research dashboard",
        page_icon="🫀",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    ROLE_LABEL_KEYS = {
        "patient": "app.role_patient",
        "doctor": "app.role_doctor",
        "design": "app.role_design",
        "evidence": "app.role_evidence",
    }

    state.init()
    state._demo_state_cached()  # warm the demonstration state once per session

    LANGUAGE = state.language()
    DIRECTION = state.direction()

    st.markdown(theme.css(LANGUAGE), unsafe_allow_html=True)
    st.markdown(f'<div class="cai-dir" dir="{DIRECTION}" lang="{LANGUAGE}">', unsafe_allow_html=True)

    # --------------------------------------------------------------------- sidebar
    with st.sidebar:
        st.markdown(
            f'<div style="font-weight:700;color:{theme.COLORS["navy"]};font-size:1.02rem;margin-bottom:2px">'
            "CardioAssist AI</div>"
            f'<div style="color:{theme.COLORS["muted"]};font-size:.78rem;margin-bottom:14px">Term 1 · UI01–UI04 + UI-R1</div>',
            unsafe_allow_html=True,
        )

        st.caption(state.t("app.sidebar_language"))
        language_labels = [catalog.LANGUAGE_LABELS[code] for code in catalog.LANGUAGES]
        language_choice = st.radio(
            state.t("app.language_label"),
            options=language_labels,
            index=language_labels.index(catalog.LANGUAGE_LABELS[LANGUAGE]),
            label_visibility="collapsed",
            key=f"language_radio_{LANGUAGE}",
        )
        language_choice = catalog.LANGUAGES[language_labels.index(language_choice)]
        if language_choice != LANGUAGE:
            # Changing the language re-renders the same pinned payload. No inference,
            # no recomputation and no reload of a scientific value happens here.
            state.set_language(language_choice)
            # The choice is mirrored into the URL so a shared link opens in the
            # same language, and so a stale ?lang= cannot fight the radio.
            st.query_params["lang"] = language_choice
            st.rerun()

        st.caption(state.t("app.language_switch_note"))
        st.divider()

        st.caption(state.t("app.mode_label"))
        role_keys = list(state.ROLES)
        role_labels = [state.t(ROLE_LABEL_KEYS[key]) for key in role_keys]
        role_choice = st.radio(
            state.t("app.mode_label"),
            options=role_labels,
            index=role_keys.index(state.role()),
            label_visibility="collapsed",
            key=f"role_radio_{state.role()}",
        )
        role_choice = role_keys[role_labels.index(role_choice)]
        if role_choice != state.role():
            state.set_role(role_choice)
            st.rerun()

        st.divider()
        options = state.nav_options()
        if options:
            st.caption(state.t("app.sidebar_nav"))
            nav_labels = list(state.nav_labels())
            current = state.screen_key()
            index = options.index(current) if current in options else 0
            # The widget key carries the current screen so that a programmatic
            # screen change never re-applies a stale widget value (which would
            # bounce the navigation between two screens forever).
            chosen_label = st.radio(
                state.t("app.sidebar_nav"),
                options=nav_labels,
                index=index,
                label_visibility="collapsed",
                key=f"nav_{state.role()}_{current}",
            )
            chosen = options[nav_labels.index(chosen_label)]
            if chosen != current:
                state.set_screen(chosen)
                st.rerun()
        else:
            st.caption(state.t("app.read_only_tag"))
            st.caption(state.t("app.sidebar_nav"))
            st.markdown(
                f"• {state.t('patient_b.gate_title') if state.role() == 'design' else state.t('evidence.title')}"
            )

        st.divider()
        ui.language_indicator(LANGUAGE)
        st.caption(state.t("app.footer"))

    # --------------------------------------------------------------------- chrome
    role_label = state.t(ROLE_LABEL_KEYS[state.role()])

    ui.masthead(
        state.t("app.title"),
        state.t("app.tagline"),
        [
            ("◆", state.t("app.synthetic_tag")),
            ("▤", f"IBEE {fixtures.IBEE_REVISION[:8]}"),
            ("⌘", f"{role_label}"),
            ("⇄", catalog.LANGUAGE_LABELS[LANGUAGE]),
        ],
    )
    ui.banner(state.t("app.demo_banner"), tone="warn", glyph="!")

    if state.role() == "patient":
        patient.render()
    elif state.role() == "doctor":
        doctor.render()
    elif state.role() == "design":
        patient_b_study.render()
    else:
        evidence.render()

    st.markdown("</div>", unsafe_allow_html=True)
    st.divider()
    st.caption(state.t("app.footer"))
    st.caption(f"UI catalog {catalog.UI_CATALOG_VERSION} · {catalog.UI_CATALOG_REVIEW_STATUS}")


if __name__ == "__main__":  # pragma: no cover - direct execution guard
    main()
