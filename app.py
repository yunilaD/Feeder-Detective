"""Feeder Detective - Streamlit web app.

    streamlit run app.py

Config, header, step router. Mobile first: one column that works from 360 px phones up to desktop.
Pages live in ui/pages.py and ui/start.py, logic in the feeder package.
"""
from __future__ import annotations

import streamlit as st

from ui import components, pages, start, state
from ui.styles import inject_css

st.set_page_config(page_title="Feeder Detective", page_icon=":material/manage_search:", layout="centered",
                   initial_sidebar_state="collapsed")
inject_css()
state.init_state()
components.guarded("header", components.header)
components.show_flash()

if state.street() is None:
    components.guarded("start", start.landing)
else:
    components.guarded("stepper", components.stepper)
    step = st.session_state.step
    components.guarded(step, pages.PAGES.get(step, pages.page_street))
    components.guarded("navigation", lambda: components.step_nav(step))
components.guarded("settings", start.settings_panel)
