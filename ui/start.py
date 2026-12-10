"""Everything that used to live in the sidebar, now on the main page: the start screen, the demo
and Reset buttons at the top of Step 1, other ways to start, and the settings and privacy panel."""
from __future__ import annotations

import streamlit as st

from feeder import config
from ui import components as c, state

DEMO_LABEL = "Try the demo street (synthetic data)"
PRIVACY_HTML = """<div class="fd-muted">Homes join only with opt-in consent. Homes are shown as codes
  (H1, H2...), never names or addresses. The app never changes or recommends changing inverter
  settings. Causes are <b>likely</b>; the distributor confirms on site.</div>"""


@state.safe_callback("load real street")
def _load_picked_real() -> None:
    state.load_real(st.session_state.get("w_real_pick"))


def _other_starts(prefix: str) -> None:
    """A real street folder (when there is one) or an empty street to fill in by hand."""
    with st.expander("Other ways to start", icon=":material/more_horiz:"):
        real = state.real_streets()
        if real:
            st.selectbox("Real street folder", real, key="w_real_pick")
            st.button("Load real street", width="stretch", icon=":material/folder_open:",
                      on_click=_load_picked_real, key=f"{prefix}_real")
        st.button("Start an empty street", width="stretch", icon=":material/add_home:",
                  on_click=state.new_empty_street, key=f"{prefix}_empty")


def landing() -> None:
    """The first screen: what the app does, and one big button to try it."""
    with st.container(key="card-landing"):
        st.markdown("### Why do rooftop solar inverters switch off at noon?")
        st.markdown(
            "When many homes on one street export solar power, the street's voltage rises, most at the far "
            "end of the line. Inverters then switch off for safety, or switch off too early because their "
            "settings are too strict. One home cannot tell which. **Comparing neighbours can.**")
        cols = st.columns(3)
        for col, (title, text) in zip(cols, [
            ("1. Neighbours share", "Screenshots or CSV exports from any inverter app, with consent."),
            ("2. Gemini reads", "Gemini turns every screenshot into readings on one shared timeline."),
            ("3. The AI detective compares", "An agent checks every switch-off against the neighbours "
                                             "and explains the likely cause in English, Sinhala and Tamil."),
        ]):
            col.markdown(f"**{title}**  \n{text}")
        st.button(DEMO_LABEL, type="primary", width="stretch", icon=":material/science:",
                  on_click=state.load_demo, key="land_demo")
        _other_starts("land")
        c.html(PRIVACY_HTML)


def top_actions() -> None:
    """Top of Step 1: load the demo street again, or Reset back to the start screen."""
    with st.container(key="row-top-actions"):
        demo, reset = st.columns([5, 2], vertical_alignment="center")
        demo.button(DEMO_LABEL, type="primary", width="stretch", icon=":material/science:",
                    on_click=state.load_demo, key="top_demo")
        reset.button("Reset", width="stretch", icon=":material/restart_alt:", on_click=state.reset_all,
                     key="top_reset", help="Clear everything and go back to the start screen")
    _other_starts("top")


def settings_panel() -> None:
    """Shown under every step: the voltage limit, the privacy promise and which engine runs."""
    with st.expander("Settings and privacy", icon=":material/settings:"):
        st.number_input("Legal upper limit (V)", min_value=230.0, max_value=260.0, step=0.1, format="%.1f",
                        key="upper", help=config.LIMIT_SOURCE, on_change=state.clear_results)
        c.html(PRIVACY_HTML)
        st.caption(f"Model: {config.GEMINI_MODEL}  \n{config.mode_label()}")
