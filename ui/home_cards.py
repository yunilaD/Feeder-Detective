"""Step 1 on phones: one card per home with number inputs for position and size, a consent
toggle, Remove, and an Add home button. The desktop table editor (ui/pages.py) edits the same
list; both save through state.update_homes, which clears old results when anything changes."""
from __future__ import annotations

from html import escape

import streamlit as st

from ui import components as c, state

FIELD_KEYS = {"position": "w_hpos", "capacity_kw": "w_hkw", "consent": "w_hcon"}


def _key(field: str, code: str) -> str:
    return f"{FIELD_KEYS[field]}_{state.rev()}_{code}"


def _saved() -> list[dict]:
    return state.meta().get("homes") or []


def next_code(homes: list[dict]) -> str:
    """The next free H-code: H7 after six homes, skipping codes already in use."""
    used = {str(h.get("code")) for h in homes}
    n = len(homes) + 1
    while f"H{n}" in used:
        n += 1
    return f"H{n}"


@state.safe_callback("edit home")
def _on_field(code: str, field: str) -> None:
    value = st.session_state.get(_key(field, code))
    if field == "consent":
        value = bool(value)
    state.update_homes([{**h, field: value} if h.get("code") == code else h for h in _saved()])


@state.safe_callback("add home")
def _add_home() -> None:
    homes = _saved()
    last = max([h.get("position") or 0 for h in homes] + [0])
    # a new home joins without consent: the owner's consent must be ticked on purpose
    new = {"code": next_code(homes), "position": last + 1, "capacity_kw": None, "consent": False}
    state.update_homes([*homes, new])


@state.safe_callback("remove home")
def _remove_home(code: str) -> None:
    state.update_homes([h for h in _saved() if h.get("code") != code])


def _card(h: dict) -> None:
    code = str(h["code"])
    cap = h.get("capacity_kw")
    with st.container(key=f"card-hedit-{code}"):
        with st.container(key=f"row-htitle-{code}"):
            title, remove = st.columns([3, 2], vertical_alignment="center")
            title.markdown(f'<div class="fd-card-title" style="margin:0">{escape(code)}</div>',
                           unsafe_allow_html=True)
            remove.button("Remove", key=f"rm_home_{code}", type="tertiary", icon=":material/delete:",
                          on_click=_remove_home, args=(code,), width="stretch")
        with st.container(key=f"row-hfields-{code}"):
            pos, size = st.columns(2)
            pos.number_input("Position", min_value=1, step=1, value=h.get("position"), key=_key("position", code),
                             on_change=_on_field, args=(code, "position"), help="1 = nearest the transformer")
            size.number_input("Size (kW)", min_value=0.0, step=0.5, format="%.1f",
                              value=None if cap is None else float(cap), key=_key("capacity_kw", code),
                              on_change=_on_field, args=(code, "capacity_kw"))
        st.toggle("Owner gave consent", value=bool(h.get("consent")), key=_key("consent", code),
                  on_change=_on_field, args=(code, "consent"))


def render() -> None:
    for h in _saved():
        _card(h)
    st.button("Add home", key="add_home", icon=":material/add_home:", width="stretch", on_click=_add_home)
    c.html('<div class="fd-small">Homes get codes H1, H2... Never enter a name or an address.</div>')
