"""Feeder Detective - Streamlit web app.

    streamlit run app.py

Config, header, step router. Pages live in ui/pages.py, logic in the feeder package.
"""
from __future__ import annotations

import streamlit as st

from ui import components, pages, state
from ui.styles import inject_css

st.set_page_config(page_title="Feeder Detective", page_icon=":material/manage_search:", layout="wide",
                   initial_sidebar_state="expanded")
inject_css()
state.init_state()
components.guarded("sidebar", pages.sidebar)
components.guarded("header", components.header)
components.show_flash()

if state.street() is None:
    components.guarded("start", pages.landing)
else:
    components.guarded("stepper", components.stepper)
    step = st.session_state.step
    components.guarded(step, pages.PAGES.get(step, pages.page_street))
