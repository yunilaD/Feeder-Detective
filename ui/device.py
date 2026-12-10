"""Is the visitor on a phone? CSS media queries handle spacing and sizes, but a few choices must
be made on the server: home cards instead of the table editor, one upload card at a time, and
compact charts. Phones are recognised by their browser's User-Agent; ?view=phone or
?view=desktop in the address overrides it (handy for demos and tests)."""
from __future__ import annotations

import re

import streamlit as st

PHONE_AGENT = re.compile(r"Mobi|iPhone|iPod", re.IGNORECASE)  # Android phones say "Mobile"; tablets do not
VIEWS = ("phone", "desktop")


def phone_agent(user_agent: str | None) -> bool:
    """True for a phone's User-Agent. iPads also say "Mobile" but have room for the desktop layout."""
    if not user_agent or "iPad" in user_agent:
        return False
    return bool(PHONE_AGENT.search(user_agent))


def is_phone() -> bool:
    view = st.query_params.get("view")
    if view in VIEWS:
        return view == "phone"
    try:
        agent = st.context.headers.get("User-Agent")
    except Exception:  # noqa: BLE001 - no request headers (bare mode): use the desktop layout
        agent = None
    return phone_agent(agent)
