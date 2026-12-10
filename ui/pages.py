"""One function per step. The start screen and settings live in ui/start.py.
Gemini and the agent are only called inside button handlers; results live in session state."""
from __future__ import annotations

import json
from html import escape

import pandas as pd
import streamlit as st

from feeder import analysis, config
from feeder.agent import run_investigation
from feeder.reports import LANGS, distributor_report, findings_table, homeowner_note
from ui import charts, components as c, device, home_cards, start, state, twin, uploads

CAUSE_ORDER = ("street_voltage", "inverter_settings", "insufficient_evidence")
TIMELINE_VIEWS = ("3D landscape", "2D charts")
TWIN_HEIGHT = 560  # the 3D street on Steps 3 and 4, phones and desktop
NOTE_SOURCE = {
    "template": "Written from the English template",
    "gemini": "Translated by Gemini (live)",
    "cache": "Translated by Gemini (cached answer)",
    "mock": "Offline mode: placeholder until Gemini runs",
    "native-speaker reviewed": "Reviewed by native speakers on the team",
    "error": "Gemini was not available; showing the English note",
}
READING_COLS = {
    "time": st.column_config.TextColumn("Time (HH:MM)"),
    "power_kw": st.column_config.NumberColumn("Power (kW)", format="%.2f"),
    "voltage_v": st.column_config.NumberColumn("Voltage (V)", format="%.1f"),
    "estimated": st.column_config.CheckboxColumn("Read off a chart"),
}
ALARM_COLS = {
    "time": st.column_config.TextColumn("Time (HH:MM)"),
    "message": st.column_config.TextColumn("Alarm"),
    "code": st.column_config.TextColumn("Code"),
}
READING_DTYPES = {"time": "object", "power_kw": "float64", "voltage_v": "float64", "estimated": "bool"}
ALARM_DTYPES = {"time": "object", "message": "object", "code": "object"}
# what the uploader accepts: phone gallery images (PNG, JPG), WebP screenshots and CSV exports
UPLOAD_TYPES = ["png", "jpg", "jpeg", "webp", "csv"]


def _rows_frame(rows: list[dict] | None, dtypes: dict[str, str]) -> pd.DataFrame:
    """Rows for a review editor. An empty list still gets typed columns so rows can be added."""
    if rows:
        return pd.DataFrame(rows)
    return pd.DataFrame({col: pd.Series(dtype=dtype) for col, dtype in dtypes.items()})


# ------------------------------------------------------------------ step 1: street
def _int_or_none(v):
    return None if v is None or pd.isna(v) else int(v)


def _float_or_none(v):
    return None if v is None or pd.isna(v) else float(v)


def _home_from_row(r: dict, original: dict | None) -> dict:
    """One editor row as a home dict. Fields the editor does not show are kept, and an empty cell
    never adds a field the saved home did not have (so loading a street does not change it)."""
    consent = r.get("consent")
    consent = None if consent is None or pd.isna(consent) else bool(consent)
    edited = {"code": r["code"], "position": _int_or_none(r.get("position")),
              "capacity_kw": _float_or_none(r.get("capacity_kw")), "consent": consent}
    if original is None:  # a new row: consent must be ticked on purpose
        return {**edited, "consent": bool(consent)}
    return {**original, **{k: v for k, v in edited.items() if v is not None or k in original}}


def _homes_from_editor(df: pd.DataFrame, original: list[dict]) -> tuple[list[dict], list[str]]:
    """Editor rows -> home dicts, plus codes used more than once (only the first such row is kept).
    Rows without a code are ignored."""
    saved: dict[str, dict] = {}
    for h in original:
        saved.setdefault(str(h.get("code")), h)
    out: list[dict] = []
    seen: set[str] = set()
    dupes: list[str] = []
    for r in df.to_dict("records"):
        code = r.get("code")
        if code is None or (isinstance(code, float) and pd.isna(code)) or not str(code).strip():
            continue
        code = str(code).strip()
        if code in seen:
            dupes += [] if code in dupes else [code]
            continue
        seen.add(code)
        out.append(_home_from_row({**r, "code": code}, saved.get(code)))
    return out, dupes


def _homes_editor() -> None:
    key = f"w_homes_{state.rev()}"
    if key not in st.session_state:  # fresh editor: start from the saved homes
        st.session_state.homes_base = pd.DataFrame(
            state.meta().get("homes") or [], columns=["code", "position", "capacity_kw", "consent"])
    edited = st.data_editor(
        st.session_state.homes_base, key=key, num_rows="dynamic", width="stretch", hide_index=True,
        column_config={
            "code": st.column_config.TextColumn("Home ID", help="H1, H2... never a name", required=True,
                                                width=90),
            "position": st.column_config.NumberColumn("Position from transformer", min_value=1, step=1,
                                                      help="1 = nearest the transformer", width=200),
            "capacity_kw": st.column_config.NumberColumn("Size (kW)", min_value=0.0, step=0.5, width=110,
                                                         help="System size in kW", format="%.1f"),
            "consent": st.column_config.CheckboxColumn("Consent", width=100),
        })
    new_homes, dupes = _homes_from_editor(edited, state.meta().get("homes") or [])
    if dupes:
        st.warning(f"Each home needs its own ID. Extra rows using {', '.join(dupes)} are ignored until "
                   "you give them a new ID.", icon=":material/warning:")
    state.update_homes(new_homes)


def page_street() -> None:
    start.top_actions()
    m = state.meta()
    left, right = st.columns([5, 6], gap="large")
    with left:
        st.markdown("#### Homes on this street")
        a, b = st.columns([3, 2])
        name = a.text_input("Street label (no exact address)", value=m.get("street_name") or "",
                            key=f"w_street_name_{state.rev()}")
        day = b.date_input("Date of data", value=pd.to_datetime(m["date"]).date() if m.get("date") else None,
                           key=f"w_street_date_{state.rev()}")
        state.update_street_details(name, day.isoformat() if day else None)
        if device.is_phone():
            home_cards.render()  # number inputs and toggles are easier to use on a touch screen
        else:
            _homes_editor()
        n = len(state.homes())
        if n < config.MIN_HOMES_FOR_COMPARISON:
            st.info(f"Add at least {config.MIN_HOMES_FOR_COMPARISON} homes so neighbours can be compared.")
        else:
            st.caption(f"{n} homes. Position 1 is nearest the transformer. Tick consent before uploading data.")
        left_out = state.left_out_homes()
        if left_out:
            st.info(f"Data from {', '.join(left_out)} is left out of the analysis: consent is not ticked "
                    "or the home was removed from the list.", icon=":material/lock:")
    with right:
        st.markdown("#### Street diagram")
        with st.container(key="card-diagram"):
            c.street_diagram(st.session_state.result)
        if not state.timeline().empty and state.homes():
            with st.expander("Street overview table"):
                ov = pd.DataFrame(state.overview()["homes"]).rename(columns={
                    "home": "Home", "position_from_transformer": "Position", "capacity_kw": "kW",
                    "data_points": "Readings", "max_voltage_v": "Max V", "minutes_above_limit": "Min above limit",
                    "trip_count": "Switch-offs"})
                st.dataframe(ov, width="stretch", hide_index=True)


# ------------------------------------------------------------------ step 2: upload
@state.safe_callback("change consent")
def _on_consent(code: str) -> None:
    state.set_consent(code, bool(st.session_state.get(f"w_consent_{state.rev()}_{code}")))


@state.safe_callback("change date")
def _on_date(code: str) -> None:
    st.session_state.dates = {**st.session_state.dates, code: st.session_state.get(f"w_date_{state.rev()}_{code}")}


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def _record_line(name: str, rec: dict | None) -> str:
    """Compact HTML status for one uploaded file (name escaped: it comes from the user)."""
    head = f'<div class="fd-file"><b>{escape(name)}</b>'
    if rec is None:
        return head + '<div class="fd-small">Waiting to be read</div></div>'
    if rec.get("error"):
        return head + f'<div class="fd-file-error">{escape(rec["error"])}</div></div>'
    s = rec["summary"]
    facts = " · ".join([_plural(s["readings"], "reading"), _plural(s["alarms"], "alarm"), s["method"],
                        f"confidence {s['confidence']}"])
    source = uploads.SOURCE_LABEL.get(rec["src"], rec["src"] or "")
    added = ' · <span style="color:#11694F;font-weight:600">added</span>' if rec.get("added") else ""
    return head + f'<div class="fd-muted">{facts}</div><div class="fd-small">{source}{added}</div></div>'


def _home_card(h: dict) -> None:
    code, rev = h["code"], state.rev()
    s = state.street()
    n_read = int((s["readings"]["home"] == code).sum())
    n_alarm = int((s["alarms"]["home"] == code).sum())
    with st.container(key=f"card-home-{code}"):
        c.html(f'<div class="fd-card-title">{escape(code)} <span class="fd-small">position '
               f'{h.get("position") or "?"} · {h.get("capacity_kw") or "?"} kW</span></div>')
        ck = f"w_consent_{rev}_{code}"
        if ck not in st.session_state:
            st.session_state[ck] = bool(h.get("consent"))
        consent = st.checkbox("Owner gave consent", key=ck, on_change=_on_consent, args=(code,))
        left_out = "" if consent or not (n_read or n_alarm) else " (left out until consent is ticked)"
        st.caption(f"On the timeline now: {n_read} readings, {n_alarm} alarms{left_out}")
        st.file_uploader("Screenshots (PNG, JPG) or CSV", type=UPLOAD_TYPES,
                         accept_multiple_files=True, key=uploads.uploader_key(code), on_change=uploads.on_upload,
                         args=(code,), disabled=not consent)
        dk = f"w_date_{rev}_{code}"
        if dk not in st.session_state:
            default = st.session_state.dates.get(code) or (
                pd.to_datetime(state.meta()["date"]).date() if state.meta().get("date") else None)
            st.session_state[dk] = default
        st.date_input("Date shown in the data", key=dk, on_change=_on_date, args=(code,), disabled=not consent)

        recs = st.session_state.extractions.get(code, {})
        if uploads.files(code):
            c.html("".join(_record_line(name, recs.get(name)) for name in uploads.files(code)))

        pending = uploads.pending_count(code)
        if st.button(f"Read with Gemini ({pending})", key=f"ai-read-{code}", type="primary",
                     icon=":material/auto_awesome:", disabled=not consent or pending == 0, width="stretch"):
            with st.spinner(f"Gemini is reading {pending} file(s) for {code}..."):
                uploads.read_home(code)
            st.rerun()
        if uploads.demo_screenshots(code) and not uploads.files(code):
            st.button("Use demo screenshots", key=f"demo-{code}", width="stretch", icon=":material/image:",
                      on_click=uploads.add_demo_screenshots, args=(code,), disabled=not consent,
                      help="Attach the synthetic demo screenshots for this home")
        if uploads.files(code):
            st.button("Clear files", key=f"clear-{code}", width="stretch", icon=":material/delete:",
                      on_click=uploads.clear_files, args=(code,))


def _read_all(homes: list[str]) -> None:
    total = sum(uploads.pending_count(h) for h in homes)
    bar = st.progress(0.0, text="Starting...")
    done = 0

    def tick(name: str, i: int, n: int) -> None:
        nonlocal done
        done += 1
        bar.progress(min(done / total, 1.0), text=f"Gemini is reading {name} ({done} of {total})")

    for h in homes:
        uploads.read_home(h, progress=tick)
    bar.empty()
    state.flash("success", f"Read {total} file(s). Review them below and add them to the timeline.")
    st.rerun()


def _review(code: str, name: str, rec: dict) -> None:
    """Preview one extraction, let the user correct it, then add it to the street."""
    s = rec["summary"]
    title = (f"{code} · {name} · {_plural(s['readings'], 'reading')}, {_plural(s['alarms'], 'alarm')}"
             + (" · added" if rec["added"] else ""))
    with st.expander(title, expanded=not rec["added"]):
        for w in rec["warnings"]:
            st.warning(w)
        key = f"{state.rev()}_{code}_{name}"
        if rec["kind"] == "csv":
            st.dataframe(rec["csv"].head(50), width="stretch", hide_index=True)
            readings, alarms = rec["csv"], pd.DataFrame()
        else:
            data = rec["data"]
            img, info = st.columns([1, 2])
            entry = uploads.files(code).get(name)
            if entry:
                img.image(entry["bytes"], caption=name, width="stretch")
            info.markdown(f"**Screen:** {data.get('screen_type') or '?'}  \n**App or brand:** "
                          f"{data.get('inverter_brand') or 'not visible'}  \n**Date:** {data.get('date') or 'not visible'}"
                          f"  \n**How it was read:** {s['method']}, confidence {s['confidence']}")
            if data.get("notes"):
                info.info(data["notes"])
            info.caption("Check and correct the values before adding. Rows marked estimated were read off a chart.")
            readings = info.data_editor(_rows_frame(data.get("readings"), READING_DTYPES), num_rows="dynamic",
                                        width="stretch", height=280, key=f"w_rd_{key}", column_config=READING_COLS)
            alarms = info.data_editor(_rows_frame(data.get("alarms"), ALARM_DTYPES), num_rows="dynamic",
                                      width="stretch", key=f"w_al_{key}", column_config=ALARM_COLS)
        if st.button(f"Add to {code} timeline", key=f"add_{key}", type="primary", disabled=rec["added"],
                     icon=":material/playlist_add:"):
            ok, msg = uploads.add_to_street(code, name, readings, alarms, st.session_state.dates.get(code))
            state.flash("success" if ok else "error", msg)
            st.rerun()


def page_upload() -> None:
    hs = state.homes()
    if not hs:
        st.info("Add homes in Step 1 first.")
        return
    consented = [h["code"] for h in hs if h.get("consent")]
    pending = sum(uploads.pending_count(h) for h in consented)
    left, right = st.columns([3, 1], vertical_alignment="bottom")
    left.markdown("#### Upload each home's inverter data")
    left.caption("Drop app screenshots (any brand) or CSV exports. Gemini reads screenshots into readings; "
                 "CSV files are read directly. Nothing is added until you review it.")
    with right:
        if st.button(f"Read all with Gemini ({pending})", key="ai-read-all", type="primary", width="stretch",
                     icon=":material/auto_awesome:", disabled=pending == 0):
            _read_all(consented)

    if device.is_phone():
        # one home at a time: pick it, then its card (consent, files, Read with Gemini) fills the screen
        codes = [h["code"] for h in hs]
        pick = c.choice("Home", codes, key=f"w_up_home_{state.rev()}")
        _home_card(next(h for h in hs if h["code"] == pick))
    else:
        cols = st.columns(3, gap="medium")
        for i, h in enumerate(hs):
            with cols[i % 3]:
                _home_card(h)

    ready = [(code, n, r) for code in consented for n, r in st.session_state.extractions.get(code, {}).items()
             if not r.get("error")]
    if ready:
        st.markdown("#### Review and add to the timeline")
        for code, name, rec in ready:
            _review(code, name, rec)


# ------------------------------------------------------------------ step 3: timeline
def _order(tl: pd.DataFrame) -> list[str]:
    order = [h["code"] for h in state.homes()]
    return order + sorted(h for h in tl["home"].unique() if h not in order)


def _timeline_metrics(tl: pd.DataFrame, limit: float) -> None:
    m = state.cached_metrics(tl, limit)
    peak = m["peak_voltage_v"]
    c.metric_cards([
        ("Homes analysed", str(m["homes"]), "with readings on the timeline", "grey"),
        ("Inverter switch-offs found", str(m["switch_offs"]), "across all homes", "red" if m["switch_offs"] else "teal"),
        ("Minutes above legal limit", f"{m['minutes_above_limit']:,}", f"all homes added up, limit {limit:.1f} V",
         "amber" if m["minutes_above_limit"] else "teal"),
        ("Highest voltage seen", f"{peak:.1f} V" if peak else "None", f"at {m['peak_home']}" if peak else "",
         "red" if peak and peak > limit else "teal"),
    ])


def _landscape_view(tl: pd.DataFrame, day, limit: float, synthetic: bool, phone: bool) -> None:
    homes = twin.twin_homes(state.meta().get("homes") or [])
    fig = twin.landscape(tl, homes, str(day), limit, synthetic, compact=phone)
    if fig is None:
        st.info("No voltage readings on this day, so there is no voltage landscape to draw. "
                "Choose 2D charts to see solar output.", icon=":material/info:")
        return
    with st.container(key="card-chart-landscape"):
        st.plotly_chart(fig, width="stretch", config=charts.PHONE_CONFIG if phone else charts.PLOT_CONFIG,
                        key="chart_landscape")
        st.caption("Time of day runs along one side and homes along the other, from the transformer to "
                   "the far end. Height and colour show voltage. Drag to turn the view; tap the surface "
                   "to read a value.")


def _chart_views(tl: pd.DataFrame, day, limit: float, synthetic: bool, phone: bool) -> None:
    tday = tl[tl["timestamp"].dt.date == day]
    order = _order(tday)
    windows = [w for w in state.cached_windows(tl) if w["start"].date() == day]
    plot_config = charts.PHONE_CONFIG if phone else charts.PLOT_CONFIG
    with st.container(key="card-chart-voltage"):
        st.markdown("#### Grid voltage at each home")
        st.plotly_chart(charts.voltage_chart(tday, order, limit, synthetic, compact=phone), width="stretch",
                        config=plot_config, key="chart_voltage")
        st.caption("Voltage rises at midday as homes export solar power, most at the far end of the line "
                   "(darker lines). A red x marks the moment an inverter switched off. Tap the chart to "
                   "read every home's value at that time.")
    with st.container(key="card-chart-power"):
        st.markdown("#### Solar output at each home")
        st.plotly_chart(charts.power_chart(tday, order, windows, synthetic, compact=phone), width="stretch",
                        config=plot_config, key="chart_power")
        st.caption("Output drops to zero while an inverter is off. The red strip shows which home was off and "
                   "when; shaded time means at least one home was off. Gaps mean no data. " + config.TIMEZONE_NOTE)


def page_timeline() -> None:
    """The 3D street first, then the numbers, then one view: the 3D landscape or the 2D charts."""
    state.mark_visited("Timeline")
    tl = state.timeline()
    if tl.empty:
        st.info("No readings yet. Add data in Step 2.")
        return
    limit, synthetic, phone = state.upper(), state.is_synthetic(), device.is_phone()
    with st.container(key="card-twin"):
        twin.street_twin(height=TWIN_HEIGHT)
    st.caption(f"Press Play to replay the day. Columns that break the red glass sheet are above the "
               f"{limit:.1f} V legal limit. Tap or hover a house for details.")
    _timeline_metrics(tl, limit)

    days = sorted(tl["timestamp"].dt.date.unique())
    view_col, day_col = st.columns([2, 1], vertical_alignment="bottom")
    with view_col:
        view = c.choice("View", list(TIMELINE_VIEWS), key="w_tl_view")
    day = day_col.selectbox("Day", days, format_func=lambda d: d.strftime("%A %d %B %Y"),
                            key=f"w_day_{state.rev()}", disabled=len(days) == 1)
    if view == TIMELINE_VIEWS[0]:
        _landscape_view(tl, day, limit, synthetic, phone)
    else:
        _chart_views(tl, day, limit, synthetic, phone)


# ------------------------------------------------------------------ step 4: investigate
def _args_text(args: dict) -> str:
    return "(" + ", ".join(f"{k}={json.dumps(v)}" for k, v in args.items()) + ")"


def _rule_steps(res: dict) -> list[str]:
    lim = res["limits"]
    return ["Offline mode: the rule-based engine ran the same analysis steps without AI."] + [
        f"- {line}" for line in (
            f"Read the voltage limits ({lim['lower_limit_v']} V to {lim['upper_limit_v']} V)",
            f"Built the street overview for {len(res['findings'])} homes",
            f"Listed {len(res['trips'])} switch-offs",
            "Compared every switch-off with the neighbours at that moment",
            "Estimated the solar energy not produced")]


def _run(tl: pd.DataFrame) -> None:
    """Run the investigation with a live status box; keep its log to show after the rerun."""
    log: list[str] = []
    calls = 0
    with st.status("The AI detective is investigating the street...", expanded=True) as box:
        def write(line: str) -> None:
            log.append(line)
            box.write(line)

        def on_call(name: str, args: dict) -> None:
            nonlocal calls
            calls += 1
            write(f"{calls}. `{name}{_args_text(args)}`")

        if not config.MOCK:
            write("Gemini is planning the investigation...")
        try:
            res = run_investigation(tl, state.included_meta(), state.alarms(), state.upper(), on_tool_call=on_call)
        except Exception as exc:  # noqa: BLE001
            state.remember_error("investigation", exc)
            box.update(label="The investigation could not finish", state="error")
            st.error("The investigation could not run. Check the homes and data in Steps 1 and 2, then try again.")
            return
        if res.get("source") == "cache":
            write("Replaying the saved agent run:")
            for i, t in enumerate(res.get("trace") or [], 1):
                write(f"{i}. `{t['tool']}{_args_text(t['args'])}`")
        elif not res.get("trace"):
            for line in _rule_steps(res):
                write(line)
        box.update(label="Investigation complete", state="complete", expanded=False)
    st.session_state.result = res
    st.session_state.run_log = log
    st.session_state.notes = {}
    st.rerun()


def _run_log(res: dict) -> None:
    log = st.session_state.get("run_log") or []
    label = f"Investigation complete: {len(res['findings'])} homes checked"
    with st.status(label, state="complete", expanded=False):
        for line in log:
            st.write(line)


def _cause_label(cause: str | None) -> str:
    return analysis.CAUSES.get(cause, {}).get("label", cause or "missing")


def _details(res: dict) -> None:
    trace = res.get("trace") or []
    with st.expander(f"How the agent investigated ({len(trace)} tool calls)", icon=":material/account_tree:"):
        if not trace:
            st.write("No agent tool calls: the rule-based engine produced these findings (offline mode).")
        for i, t in enumerate(trace, 1):
            st.markdown(f"**{i}. {t['tool']}**`{_args_text(t['args'])}`")
            st.json(t["result"], expanded=False)
    with st.expander("Cross-check without AI", icon=":material/fact_check:"):
        rows = res.get("cross_check") or []
        differ = [r["home"] for r in rows if not r["agree"]]
        if res.get("source") not in ("gemini", "cache"):
            st.info("Offline mode: the rule-based engine produced these findings, so both columns match by design.")
        elif differ:
            st.warning(f"They differ on {', '.join(differ)}. Check these homes by hand before sending the report.")
        else:
            st.success("Agent and rule-based agree on every home.")
        st.dataframe(pd.DataFrame([{"Home": r["home"], "Agent": _cause_label(r["agent"]),
                                    "Rule-based": _cause_label(r["rules"]), "Agree": "Yes" if r["agree"] else "No"}
                                   for r in rows]), width="stretch", hide_index=True)
    with st.expander("All switch-off events", icon=":material/list:"):
        trips = pd.DataFrame([{"Trip": t["trip_id"], "Home": t["home"], "Start": t["start"], "End": t["end"],
                               "Minutes": t["duration_min"], "Voltage (V)": t["voltage_at_trip_v"],
                               "Alarm": t.get("alarm") or "", "Likely cause": t["label"],
                               "Est. kWh": t["energy"]["kwh"]} for t in res["trips"]])
        st.dataframe(trips, width="stretch", hide_index=True)


def _finding_cards(res: dict) -> None:
    """One card per likely cause (two per row on wide screens, full width on phones)."""
    groups = {cause: [f for f in res["findings"] if f["cause"] == cause] for cause in CAUSE_ORDER}
    shown = [cause for cause in CAUSE_ORDER if groups[cause]]
    for i in range(0, len(shown), 2):
        cols = st.columns(2, gap="medium")
        for col, cause in zip(cols, shown[i:i + 2]):
            with col:
                c.finding_card(cause, groups[cause])
    running = [f["home"] for f in res["findings"] if f["cause"] == "no_trips"]
    if running:
        with st.container(key="card-cause-no_trips"):
            c.html(f'<div class="fd-card-title">Running normally</div>{c.chips(running)}'
                   '<div class="fd-muted">No switch-offs found for these homes.</div>')


def _result_metrics(res: dict) -> None:
    t = res["totals"]
    c.metric_cards([
        ("Likely street voltage problem", str(t["street_voltage"]), "homes", "red"),
        ("Inverters likely set too strictly", str(t["inverter_settings"]), "homes", "amber"),
        ("Switch-offs investigated", str(len(res["trips"])), "across the street", "grey"),
        ("Energy not produced", f"{t['kwh_lost']:.1f} kWh", "estimated", "amber"),
    ])


def page_investigate() -> None:
    """Run button, then the answer: summary, 3D street with findings, finding cards, numbers,
    and how the agent got there (run log and tool calls) at the end."""
    tl = state.timeline()
    if tl.empty:
        st.info("No readings yet. Add data in Step 2.")
        return
    res = st.session_state.result
    left, right = st.columns([3, 1], vertical_alignment="center")  # stacked on phones: full-width button
    left.markdown("#### Ask the AI detective")
    left.caption("A Google ADK agent with six analysis tools compares neighbours at every switch-off and "
                 "decides the likely cause. Every finding separates observed facts from estimates.")
    with right:
        run = st.button("Run AI investigation" if not res else "Run again", key="ai-run", type="primary",
                        width="stretch", icon=":material/smart_toy:")
    if run:
        _run(tl)
        return
    if not res:
        with st.container(key="card-diagram"):
            c.street_diagram(None)
        return
    with st.container(key="card-summary"):
        tag = c.badge("ai") if res.get("source") in ("gemini", "cache") else ""
        c.html(f'{tag}<span class="fd-summary">{escape(res["summary"])}</span>')
    st.caption(c.engine_label(res))
    if res.get("note"):
        st.info(res["note"])
    with st.container(key="card-twin"):
        twin.street_twin(res["findings"], height=TWIN_HEIGHT)
    st.caption("Amber ring: inverter settings likely too strict. Red ring and OFF badge: the inverter is "
               "switched off at that moment. Press Play to replay the day; tap or hover a house for details.")
    _finding_cards(res)
    _result_metrics(res)
    _run_log(res)
    _details(res)


# ------------------------------------------------------------------ step 5: reports
def _write_notes(codes: list[str], res: dict) -> None:
    by_home = {f["home"]: f for f in res["findings"]}
    notes = dict(st.session_state.notes)
    jobs = [(h, lang) for h in codes for lang in LANGS]
    bar = st.progress(0.0, text="Writing notes...")
    for i, (h, lang) in enumerate(jobs, 1):
        bar.progress(i / len(jobs), text=f"Writing the {LANGS[lang]} note for {h} ({i} of {len(jobs)})")
        try:
            notes[(h, lang)] = homeowner_note(by_home[h], lang, state.is_synthetic())
        except Exception as exc:  # noqa: BLE001 - fall back to the English template
            state.remember_error(f"note {h} {lang}", exc)
            notes[(h, lang)] = (homeowner_note(by_home[h], "en", state.is_synthetic())[0], "error")
    bar.empty()
    st.session_state.notes = notes
    st.rerun()


def _note_view(home: str, lang: str) -> None:
    note = st.session_state.notes.get((home, lang))
    if not note:
        st.info("Press **Write notes** to create this note.")
    else:
        text, src = note
        with st.container(key=f"card-note-{lang}"):
            c.html('<div class="fd-note">' + escape(text).replace("\n", "<br>") + "</div>")
        st.caption(NOTE_SOURCE.get(src, src))
    if lang != "en" and (not note or note[1] != "native-speaker reviewed"):
        st.caption("To be reviewed by native speakers on the team before it is sent.")


def page_reports() -> None:
    res = st.session_state.result
    if not res:
        st.info("Run the investigation in Step 4 first.")
        st.button("Go to Step 4", on_click=state.go, args=("Investigate",), type="primary")
        return
    _notes_section(res)
    _report_section(res)


def _notes_section(res: dict) -> None:
    """Pick a home and a language, write the notes with Gemini on a button press, show one note."""
    findings = res["findings"]
    codes = [f["home"] for f in findings]
    flagged = [f["home"] for f in findings if f["cause"] in ("inverter_settings", "street_voltage")]
    st.markdown("#### Notes for homeowners")
    if not codes:
        st.info("No homes to write notes for: the investigation found no homes with data.")
        return
    pick_home, pick_lang = st.columns([3, 2], vertical_alignment="bottom")
    with pick_home:
        home = c.choice("Home", codes, key=f"w_report_home_{state.rev()}", default=(flagged or codes)[0])
    with pick_lang:
        lang = c.choice("Language", list(LANGS), key="w_note_lang", format_func=LANGS.get)
    one_col, all_col = st.columns(2)
    one = one_col.button(f"Write notes for {home}", key="ai-notes-one", type="primary", width="stretch",
                         icon=":material/translate:")
    every = all_col.button("Write notes for all", key="ai-notes-all", width="stretch")
    if one or every:
        _write_notes([home] if one else codes, res)
    _note_view(home, lang)


def _report_section(res: dict) -> None:
    st.markdown("#### Evidence report for the distributor")
    report = distributor_report(res, state.meta())
    with st.container(key="card-report", height=560):
        st.markdown(report)
    x, y, z = st.columns(3)
    x.download_button("Distributor report (Markdown)", report, "feeder_detective_report.md", "text/markdown",
                      width="stretch", icon=":material/download:", type="primary")
    y.download_button("Findings (CSV)", findings_table(res).to_csv(index=False), "findings.csv", "text/csv",
                      width="stretch", icon=":material/download:")
    z.download_button("Street timeline (CSV)", state.timeline().to_csv(index=False), "street_timeline.csv",
                      "text/csv", width="stretch", icon=":material/download:")


PAGES = {"Street": page_street, "Upload": page_upload, "Timeline": page_timeline,
         "Investigate": page_investigate, "Reports": page_reports}
