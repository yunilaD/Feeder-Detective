"""Reusable pieces of the page: header, stepper, metric cards, chips, badges, finding cards,
the street diagram block and the Next button. All user-entered text is HTML-escaped."""
from __future__ import annotations

from html import escape
from typing import Callable

import streamlit as st

from feeder import analysis, config
from ui import charts, device, state
from ui.styles import AMBER, CAUSE_COLOUR, GREY, RED, TEAL

# Short labels that fit under a house in the street diagram
DIAGRAM_LABEL = {"street_voltage": "Tripped", "inverter_settings": "Settings<br>suspect",
                 "insufficient_evidence": "No data", "no_trips": "Running"}

STEP_ICONS = {"Street": "home_pin", "Upload": "upload_file", "Timeline": "timeline",
              "Investigate": "manage_search", "Reports": "description"}


def html(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


# ------------------------------------------------------------------ header and steps
def header() -> None:
    """Title, subtitle and the status pills on the right."""
    ai = ('<span class="fd-pill fd-pill--blue">Gemini connected</span>' if not config.MOCK
          else '<span class="fd-pill fd-pill--grey">Offline mode</span>')
    data = ""
    if state.street() is not None:
        data = ('<span class="fd-pill fd-pill--amber">Synthetic demo data</span>' if state.is_synthetic()
                else '<span class="fd-pill fd-pill--teal">Real data</span>')
    html(f"""<div class="fd-header">
      <div><div class="fd-title">Feeder Detective</div>
      <div class="fd-subtitle">Finding the streets and inverters that put the grid at risk</div></div>
      <div class="fd-pills">{ai}{data}</div></div>""")


@state.safe_callback("change step")
def _on_nav() -> None:
    picked = st.session_state.get("w_step_nav")
    if picked in state.STEPS:
        st.session_state.step = picked


def stepper() -> None:
    """Clickable 5-step control with ticks for completed steps and a progress bar under it."""
    current = st.session_state.step
    done = state.completed_steps()
    st.session_state.w_step_nav = current  # keep the control in step with Next buttons

    def label(step: str) -> str:
        n = state.STEPS.index(step) + 1
        icon = "check_circle" if step in done else STEP_ICONS[step]
        return f":material/{icon}: {n} {step}"

    st.segmented_control("Steps", state.STEPS, key="w_step_nav", format_func=label, on_change=_on_nav,
                         label_visibility="collapsed", width="stretch")
    bars = "".join(f'<span class="{"current" if s == current else "done" if s in done else ""}"></span>'
                   for s in state.STEPS)
    # wide screens show the clickable bar above; phones show a compact "Step 2 of 5 · Upload" line
    n, total = state.STEPS.index(current) + 1, len(state.STEPS)
    phone = (f'<div class="fd-phone-steps"><div class="fd-phone-step">Step {n} of {total} · {escape(current)}</div>'
             f'<div class="fd-phone-bar" role="progressbar" aria-label="Progress" aria-valuemin="1" '
             f'aria-valuemax="{total}" aria-valuenow="{n}"><span style="width:{round(100 * n / total)}%"></span>'
             f'</div></div>')
    html(f'<div class="fd-steps">{bars}</div>{phone}')


def _next_blocked(step: str) -> bool:
    """Upload needs at least one reading on the timeline before the analysis steps make sense."""
    return step == "Upload" and state.street()["readings"].empty


def step_nav(step: str) -> None:
    """Large Back and Next buttons at the bottom of every step (side by side, also on phones)."""
    i = state.STEPS.index(step)
    st.divider()
    with st.container(key="row-step-nav"):
        back, _, forward = st.columns([1, 2, 1])
        if i > 0:
            prev = state.STEPS[i - 1]
            back.button("Back", key=f"back_{step}", width="stretch", icon=":material/arrow_back:",
                        on_click=state.go, args=(prev,), help=f"Back to {prev}")
        if i + 1 < len(state.STEPS):
            nxt = state.STEPS[i + 1]
            forward.button(f"Next: {nxt}", key=f"next_{step}", type="primary", width="stretch",
                           icon=":material/arrow_forward:", on_click=state.go, args=(nxt,),
                           disabled=_next_blocked(step))


def _restore_choice(key: str) -> None:
    """Tapping the selected option again would leave nothing selected: keep the last choice."""
    if st.session_state.get(key) is None:
        st.session_state[key] = st.session_state.get(f"_last_{key}")


def choice(label: str, options: list[str], key: str, default: str | None = None, **kwargs) -> str:
    """A horizontal segmented control that always has exactly one option selected."""
    if st.session_state.get(key) not in options:
        last = st.session_state.get(f"_last_{key}")
        st.session_state[key] = last if last in options else default if default in options else options[0]
    value = st.segmented_control(label, options, key=key, on_change=_restore_choice, args=(key,), **kwargs)
    st.session_state[f"_last_{key}"] = value
    return value


# ------------------------------------------------------------------ small pieces
def chips(codes: list[str]) -> str:
    return "".join(f'<span class="fd-chip">{escape(str(c))}</span>' for c in codes)


def badge(kind: str) -> str:
    text = {"observed": "OBSERVED", "estimated": "ESTIMATED", "ai": "AI"}[kind]
    return f'<span class="fd-badge fd-badge--{kind}">{text}</span>'


def metric_cards(items: list[tuple[str, str, str, str]]) -> None:
    """Row of big-number cards. Each item: (label, value, hint, tone) with tone in red/amber/teal/grey."""
    cards = "".join(
        f'<div class="fd-metric {tone}"><div class="label">{escape(label)}</div>'
        f'<div class="value">{escape(value)}</div><div class="hint">{escape(hint)}</div></div>'
        for label, value, hint, tone in items)
    html(f'<div class="fd-metrics">{cards}</div>')


def evidence(observed: list[str], estimated: list[str]) -> str:
    rows = [f'<div class="fd-evidence">{badge("observed")}{escape(o)}</div>' for o in observed]
    rows += [f'<div class="fd-evidence">{badge("estimated")}{escape(e)}</div>' for e in estimated]
    return "".join(rows)


def diagram_legend(analysed: bool, has_voltage: bool) -> None:
    items = ([(TEAL, "Running"), (RED, "Tripped: street voltage"), (AMBER, "Settings suspect"),
              (GREY, "Not enough data")] if analysed else [(GREY, "Not analysed yet")])
    note = '<span class="fd-small">Number under each home: highest voltage seen (V)</span>' if has_voltage else ""
    html('<div class="fd-legend">' + "".join(f'<span><i style="background:{c}"></i>{t}</span>'
                                              for c, t in items) + note + "</div>")


def street_diagram(result: dict | None = None) -> None:
    """The street drawing: grey before the investigation, coloured by likely cause after it."""
    homes = state.homes()
    if not homes:
        st.info("Add homes to the table to draw the street.")
        return
    status, peaks = None, {}
    if result:
        status = {f["home"]: (CAUSE_COLOUR.get(f["cause"], GREY), DIAGRAM_LABEL.get(f["cause"], ""))
                  for f in result["findings"]}
    tl = state.timeline()
    if not tl.empty:
        peaks = {h["home"]: h["max_voltage_v"] for h in state.overview()["homes"]}
    st.plotly_chart(charts.street_diagram(homes, status, peaks, compact=device.is_phone()), width="stretch",
                    config=charts.STATIC_CONFIG,
                    key=f"diagram_{'result' if result else 'plain'}")
    diagram_legend(bool(result), bool(peaks))


def finding_card(cause: str, findings: list[dict]) -> None:
    """One card per likely cause: affected homes as chips, observed and estimated evidence,
    and who can fix it."""
    info = analysis.CAUSES[cause]
    homes = [f["home"] for f in findings]
    observed = list(dict.fromkeys(o for f in findings for o in f["observed"]))
    estimated = list(dict.fromkeys(e for f in findings for e in f["estimated"]))
    with st.container(key=f"card-cause-{cause}"):
        html(f'<div class="fd-card-title">{escape(info["label"])}</div>{chips(homes)}')
        if observed or estimated:
            html(evidence(observed, estimated))
        html(f'<div class="fd-section">Who can fix it</div><div>{escape(info["who_fixes"])}</div>')


def engine_label(result: dict) -> str:
    src = result.get("source")
    if src == "gemini":
        return "Engine: live Gemini (ADK agent)"
    if src == "cache":
        return "Engine: cached Gemini answer (ADK agent)"
    return "Engine: rule-based, offline"


# ------------------------------------------------------------------ safety
def guarded(where: str, render: Callable[[], None]) -> None:
    """Run one page. Any unexpected error becomes a friendly message, never a traceback."""
    try:
        render()
    except Exception as exc:  # noqa: BLE001 - st.rerun/st.stop are BaseException and pass through
        state.remember_error(where, exc)
        st.error("Something went wrong on this step. Your data is safe. Try the step again, or press "
                 "Reset at the top of Step 1 to start over.", icon=":material/error:")


def show_flash() -> None:
    for kind, message in st.session_state.get("flash", []):
        (st.error if kind == "error" else st.success if kind == "success" else st.info)(message)
    st.session_state.flash = []
