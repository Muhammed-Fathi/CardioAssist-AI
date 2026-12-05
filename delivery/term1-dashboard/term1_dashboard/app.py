"""Streamlit application shell.

Run with::

    streamlit run delivery/term1-dashboard/app.py

The shell owns four things and nothing else: the mode (demonstration or
connected), the language chrome, the navigation, and the banners. Screen bodies
live in ``views/``.

Two modes, chosen explicitly and never switched by a fallback:

* **A — standalone fabricated demonstration.** The pinned IBEE fixtures, the
  visual design, the design study and the reviewer evidence. The sidebar can
  preview a role because nothing is authenticated; every write is refused.
* **B — connected educational application.** The served D5-C application. The
  session issued by the backend owns the role, so the sidebar has no role
  selector at all -- only the screens that role may open. A failed request is
  rendered as a failure and never answered from a fixture.

Role isolation still holds in both modes. In the demonstration, the sidebar builds
its screen list from :func:`term1_dashboard.state.nav_options`, which returns
patient screens for ``role == "patient"`` and doctor screens for
``role == "doctor"``, so a patient-role session has no route to the design study
or to any scientific screen. In connected mode the role comes from the backend and
:data:`term1_dashboard.views.connected.screens_for` filters the same way.
"""
from __future__ import annotations

import streamlit as st

from term1_dashboard import client, state
from term1_dashboard.i18n import catalog
from term1_dashboard.ibee import fixtures
from term1_dashboard.ui import components as ui
from term1_dashboard.ui import theme
from term1_dashboard.views import connected, doctor, evidence, patient, patient_b_study


def _language_control() -> str:
    """The language radio, identical in both modes.

    Changing the language re-renders the payload already in hand. It issues no
    request in connected mode (the scientific read is fetched once for both
    languages) and cannot execute inference in either mode.
    """

    language = state.language()
    st.caption(state.t("app.sidebar_language"))
    language_labels = [catalog.LANGUAGE_LABELS[code] for code in catalog.LANGUAGES]
    choice = st.radio(
        state.t("app.language_label"),
        options=language_labels,
        index=language_labels.index(catalog.LANGUAGE_LABELS[language]),
        label_visibility="collapsed",
        key=f"language_radio_{language}_{client.mode()}",
    )
    chosen = catalog.LANGUAGES[language_labels.index(choice)]
    if chosen != language:
        state.set_language(chosen)
        st.query_params["lang"] = chosen
        st.rerun()
    st.caption(state.t("app.language_switch_note"))
    return chosen


def _mode_switch() -> None:
    """The mode control. Visible, explicit, and never automatic."""

    st.caption(state.t("connected.mode_label"))
    current = client.mode()
    options = (client.MODE_DEMO, client.MODE_CONNECTED)
    labels = (state.t("connected.mode_demo"), state.t("connected.mode_connected"))
    choice = st.radio(
        state.t("connected.mode_label"),
        options=labels,
        index=options.index(current),
        label_visibility="collapsed",
        key=f"mode_switch_{current}",
    )
    chosen = options[labels.index(choice)]
    if chosen != current:
        client._drop_transport()
        conn = client.connection()
        conn.mode = chosen
        conn.role = ""
        conn.user_id = ""
        st.session_state.pop("connected_screen", None)
        st.rerun()
    st.caption(state.t("connected.mode_demo_note") if current == client.MODE_DEMO
               else state.t("connected.mode_connected_note"))


def _demo_sidebar(language: str) -> None:
    ROLE_LABEL_KEYS = {
        "patient": "app.role_patient",
        "doctor": "app.role_doctor",
        "design": "app.role_design",
        "evidence": "app.role_evidence",
    }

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
    ui.language_indicator(language)


def _demo_body(language: str) -> None:
    ROLE_LABEL_KEYS = {
        "patient": "app.role_patient",
        "doctor": "app.role_doctor",
        "design": "app.role_design",
        "evidence": "app.role_evidence",
    }
    role_label = state.t(ROLE_LABEL_KEYS[state.role()])
    ui.masthead(
        state.t("app.title"),
        state.t("app.tagline"),
        [
            ("◆", state.t("app.synthetic_tag")),
            ("▤", f"IBEE {fixtures.IBEE_REVISION[:8]}"),
            ("⌘", f"{role_label}"),
            ("⇄", catalog.LANGUAGE_LABELS[language]),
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


def _connected_body(language: str) -> None:
    conn = client.connection()
    role_label = conn.role or state.t("common.not_available")
    ui.masthead(
        state.t("app.title"),
        state.t("connected.mode_connected"),
        [
            ("⇄", role_label),
            ("▤", conn.base_url or "—"),
            ("⇢", "D5-C"),
            ("⇄", catalog.LANGUAGE_LABELS[language]),
        ],
    )
    if client.signed_in():
        ui.banner(state.t("connected.mode_connected_note"), tone="info", glyph="ⓘ")
        if conn.password_change_required:
            ui.banner(state.t("connected.password_change_required"), tone="warn", glyph="!")
    else:
        ui.banner(state.t("connected.signin_lead"), tone="info", glyph="ⓘ")
    connected.render_connected()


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

    state.init()
    state._demo_state_cached()  # warm the demonstration state once per session

    # A ``?mode=`` deep link selects a mode the same way ``?role=`` selects a demo
    # view: it can only choose between the two declared modes, and it drops any
    # credential when it changes.
    requested_mode = st.query_params.get("mode")
    if requested_mode in client.MODES and requested_mode != client.mode():
        client._drop_transport()
        client.connection().mode = requested_mode

    LANGUAGE = state.language()
    DIRECTION = state.direction()

    st.markdown(theme.css(LANGUAGE), unsafe_allow_html=True)
    st.markdown(f'<div class="cai-dir" dir="{DIRECTION}" lang="{LANGUAGE}">', unsafe_allow_html=True)

    with st.sidebar:
        st.markdown(
            f'<div style="font-weight:700;color:{theme.COLORS["navy"]};font-size:1.02rem;margin-bottom:2px">'
            "CardioAssist AI</div>"
            f'<div style="color:{theme.COLORS["muted"]};font-size:.78rem;margin-bottom:14px">'
            "Term 1 · UI-R2 connected preparation</div>",
            unsafe_allow_html=True,
        )
        language = _language_control()
        st.divider()
        _mode_switch()
        st.divider()

        if client.connected():
            connected.sidebar_identity_and_nav()
        else:
            _demo_sidebar(language)

        st.divider()
        st.caption(state.t("app.footer"))

    if client.connected():
        _connected_body(LANGUAGE)
    else:
        _demo_body(LANGUAGE)

    st.markdown("</div>", unsafe_allow_html=True)
    st.divider()
    st.caption(state.t("app.footer"))
    st.caption(f"UI catalog {catalog.UI_CATALOG_VERSION} · {catalog.UI_CATALOG_REVIEW_STATUS}")


if __name__ == "__main__":  # pragma: no cover - direct execution guard
    main()
