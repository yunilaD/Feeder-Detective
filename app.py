"""Feeder Detective - Streamlit web app.

    streamlit run app.py

Owner: C (app and demo). Tabs: Street, Upload, Street timeline, Detective, Reports.
"""
from __future__ import annotations

import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from feeder import config
from feeder.agent import run_investigation
from feeder.analysis import street_overview
from feeder.reader import read_csv, read_screenshot, screenshot_to_frames
from feeder.reports import LANGS, distributor_report, homeowner_note
from feeder.timeline import (build_timeline, empty_alarms, empty_readings, load_street,
                             merge_readings, normalise_alarms)

st.set_page_config(page_title="Feeder Detective", page_icon="🔎", layout="wide")

CAUSE_STYLE = {
    "street_voltage": ("🔴", "#e74c3c"),
    "inverter_settings": ("🟠", "#f39c12"),
    "insufficient_evidence": ("⚪", "#95a5a6"),
    "no_trips": ("🟢", "#27ae60"),
}
SOURCE_BADGE = {"cache": "💾 cached Gemini answer", "gemini": "✨ live Gemini", "mock": "🧪 mock (no key)",
                "fallback": "⚠️ fallback", "template": "📝 template", "native-speaker reviewed": "✅ reviewed"}
HOME_COLOURS = ["#1f77b4", "#2ca02c", "#ff7f0e", "#9467bd", "#d62728", "#8c564b", "#e377c2", "#17becf"]


# ------------------------------------------------------------------ state
def set_street(street: dict):
    st.session_state.street = street
    st.session_state.pop("result", None)


def new_street():
    set_street({"meta": {"street_name": "New street", "synthetic": False, "date": None, "homes": []},
                "readings": empty_readings(), "alarms": empty_alarms()})


street = st.session_state.get("street")

# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.title("🔎 Feeder Detective")
    st.caption("Compare neighbouring rooftop solar homes to find street overvoltage "
               "and inverters that switch off too early.")
    st.info(config.mode_label())

    if st.button("Load synthetic demo street", use_container_width=True, type="primary"):
        if not (config.SAMPLE_DIR / "street.json").exists():
            st.error("Run `python scripts/make_sample_data.py` first.")
        else:
            set_street(load_street(config.SAMPLE_DIR))
            st.rerun()

    real = sorted(p for p in config.REAL_DIR.glob("*") if (p / "street.json").exists()) \
        if config.REAL_DIR.exists() else []
    if real:
        pick = st.selectbox("Real street folder", [p.name for p in real])
        if st.button("Load real street", use_container_width=True):
            set_street(load_street(config.REAL_DIR / pick))
            st.rerun()
    if st.button("Start an empty street", use_container_width=True):
        new_street()
        st.rerun()

    upper = st.number_input("Upper voltage reference (V)", 230.0, 260.0, config.UPPER_LIMIT_V, 0.1,
                            help=config.LIMIT_SOURCE)
    st.caption("Safeguards: consent first · home codes, never names · "
               "never recommends changing inverter settings · causes are 'likely', confirmed by the distributor.")

st.title("Feeder Detective")
if street is None:
    st.markdown("### Why do rooftop solar inverters switch off at noon?\n"
                "When many homes on one street export solar power, the street's voltage rises, most at the "
                "far end. Inverters then switch off for safety, or too early if their settings are too strict. "
                "One home can't tell which. **Comparing neighbours can.**")
    st.info("👈 Click **Load synthetic demo street** to start, or **Start an empty street** to upload real data.")
    st.stop()

meta = street["meta"]
if meta.get("synthetic"):
    st.warning("🧪 **SYNTHETIC DEMO DATA**: generated to match patterns PUCSL describes. Not real homes.")
else:
    st.success("🏠 **Real data**: shared with consent. Homes shown as codes only.")

tl = build_timeline(street["readings"], meta)

tab_street, tab_upload, tab_tl, tab_det, tab_rep = st.tabs(
    ["🏘️ Street", "📤 Upload", "📈 Street timeline", "🕵️ Detective", "📄 Reports"])

# ------------------------------------------------------------------ Street
with tab_street:
    c1, c2 = st.columns([2, 1])
    meta["street_name"] = c1.text_input("Street label (no exact address)", meta.get("street_name", ""))
    d = c2.date_input("Date of data", pd.to_datetime(meta["date"]).date() if meta.get("date") else None)
    meta["date"] = d.isoformat() if d else None

    st.subheader("Homes (1 = nearest the transformer)")
    homes_df = pd.DataFrame(meta.get("homes") or [], columns=["code", "position", "capacity_kw", "consent"])
    edited = st.data_editor(
        homes_df, num_rows="dynamic", use_container_width=True, key="homes_editor",
        column_config={
            "code": st.column_config.TextColumn("Home code", help="H1, H2... never a name", required=True),
            "position": st.column_config.NumberColumn("Position from transformer", min_value=1, step=1),
            "capacity_kw": st.column_config.NumberColumn("System size (kW)", min_value=0.0, step=0.5),
            "consent": st.column_config.CheckboxColumn("Consent recorded"),
        })
    meta["homes"] = [{k: (None if pd.isna(v) else v) for k, v in r.items()}
                     for r in edited.dropna(subset=["code"]).to_dict("records")]

    if not tl.empty and meta["homes"]:
        ov = street_overview(tl, meta, upper)
        st.subheader("Overview")
        st.dataframe(pd.DataFrame(ov["homes"]), use_container_width=True, hide_index=True)
    if len(meta["homes"]) < config.MIN_HOMES_FOR_COMPARISON:
        st.info(f"Add at least {config.MIN_HOMES_FOR_COMPARISON} homes so neighbours can be compared.")

# ------------------------------------------------------------------ Upload
with tab_upload:
    consented = [h["code"] for h in meta.get("homes", []) if h.get("consent")]
    if not consented:
        st.warning("Add a home with **Consent recorded** ticked in the Street tab first.")
    else:
        c1, c2 = st.columns(2)
        home = c1.selectbox("Home", consented, key="upload_home")
        day = c2.date_input("Date shown in the data", pd.to_datetime(meta["date"]).date()
                            if meta.get("date") else None, key="upload_date")
        up = st.file_uploader("Inverter app screenshot (PNG/JPG) or CSV export",
                              type=["png", "jpg", "jpeg", "webp", "csv"])
        if up is not None and up.size > 10 * 1024 * 1024:
            st.error("File too large (max 10 MB).")
        elif up is not None and up.name.lower().endswith(".csv"):
            df, warns = read_csv(up.getvalue(), home)
            for w in warns:
                st.warning(w)
            st.dataframe(df.head(50), use_container_width=True)
            if st.button(f"Add {len(df)} readings to {home}", type="primary"):
                street["readings"] = merge_readings(street["readings"], df)
                st.session_state.pop("result", None)
                st.success("Added.")
                st.rerun()
        elif up is not None:
            ci, cd = st.columns([1, 1])
            ci.image(up, caption=up.name, use_container_width=True)
            if cd.button("Read with Gemini", type="primary"):
                with st.spinner("Gemini is reading the screenshot..."):
                    data, src = read_screenshot(up.getvalue(), up.type or "image/png")
                st.session_state.read = {"name": up.name, "data": data, "src": src}
            r = st.session_state.get("read")
            if r and r["name"] == up.name:
                data = r["data"]
                cd.caption(SOURCE_BADGE.get(r["src"], r["src"]))
                cd.write(f"**Type:** {data.get('screen_type')} · **Brand:** {data.get('inverter_brand') or '?'} "
                         f"· **Date:** {data.get('date') or 'not visible'}")
                if data.get("notes"):
                    cd.info(data["notes"])
                st.markdown("**Review and correct before adding** (estimated = read off a chart):")
                readings = st.data_editor(pd.DataFrame(data.get("readings") or []), num_rows="dynamic",
                                          use_container_width=True, key="rd_edit")
                alarms = st.data_editor(pd.DataFrame(data.get("alarms") or []), num_rows="dynamic",
                                        use_container_width=True, key="al_edit")
                if st.button(f"Add to {home}", type="primary"):
                    fixed = {**data, "readings": readings.to_dict("records"), "alarms": alarms.to_dict("records")}
                    rd, al = screenshot_to_frames(fixed, home, (day or pd.Timestamp.today()).isoformat()
                                                  if not isinstance(day, str) else day)
                    if not rd.empty:
                        street["readings"] = merge_readings(street["readings"], rd.drop(columns="estimated"))
                    if not al.empty:
                        street["alarms"] = normalise_alarms(pd.concat([street["alarms"], al], ignore_index=True))
                    st.session_state.pop("result", None)
                    st.success(f"Added {len(rd)} readings and {len(al)} alarms to {home}.")
        demo_shots = config.SAMPLE_DIR / "screenshots"
        if meta.get("synthetic") and demo_shots.exists():
            st.caption(f"Demo screenshots to try: `{demo_shots.relative_to(config.ROOT)}`")

# ------------------------------------------------------------------ Timeline
with tab_tl:
    if tl.empty:
        st.info("No readings yet. Upload data in the Upload tab.")
    else:
        order = [h["code"] for h in sorted(meta["homes"], key=lambda h: h.get("position") or 99)]
        order += [h for h in tl["home"].unique() if h not in order]
        fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.62, 0.38], vertical_spacing=0.06,
                            subplot_titles=("Grid voltage (V)", "Solar output (kW)"))
        for i, h in enumerate(order):
            g = tl[tl["home"] == h]
            if g.empty:
                continue
            col = HOME_COLOURS[i % len(HOME_COLOURS)]
            fig.add_trace(go.Scatter(x=g["timestamp"], y=g["voltage_v"], name=h, line=dict(color=col),
                                     legendgroup=h, connectgaps=False), 1, 1)
            fig.add_trace(go.Scatter(x=g["timestamp"], y=g["power_kw"], name=h, line=dict(color=col),
                                     legendgroup=h, showlegend=False, connectgaps=False), 2, 1)
            starts = g[g["tripped"] & ~g["tripped"].shift(fill_value=False)]
            if not starts.empty:
                fig.add_trace(go.Scatter(x=starts["timestamp"], y=starts["voltage_v"], mode="markers",
                                         marker=dict(symbol="x", size=13, color="red", line=dict(width=2)),
                                         name=f"{h} switched off", legendgroup=h, showlegend=False,
                                         hovertemplate=f"{h} switched off<br>%{{x}}<br>%{{y}} V<extra></extra>"),
                              1, 1)
        fig.add_hline(y=upper, line=dict(color="red", dash="dash"), row=1, col=1,
                      annotation_text=f"Upper reference {upper} V", annotation_position="top left")
        fig.update_layout(height=640, hovermode="x unified", legend_title="Home (by position)",
                          margin=dict(t=40, b=20))
        st.plotly_chart(fig, use_container_width=True)
        st.caption("Red ✕ = inverter switched off. Gaps = no data (never filled in). " + config.TIMEZONE_NOTE)

# ------------------------------------------------------------------ Detective
with tab_det:
    if tl.empty:
        st.info("No readings yet.")
    else:
        if st.button("🕵️ Run investigation", type="primary"):
            with st.spinner("The detective is investigating..."):
                st.session_state.result = run_investigation(tl, meta, street["alarms"], upper)
        res = st.session_state.get("result")
        if res:
            st.caption(f"Engine: **{res['engine']}** · {SOURCE_BADGE.get(res.get('source'), res.get('source'))}")
            if res.get("note"):
                st.info(res["note"])
            st.markdown(f"#### {res['summary']}")
            m1, m2, m3 = st.columns(3)
            m1.metric("Likely street voltage problem", res["totals"]["street_voltage"])
            m2.metric("Inverters likely set too strictly", res["totals"]["inverter_settings"])
            m3.metric("Energy not produced (estimated)", f"{res['totals']['kwh_lost']} kWh")

            for f in res["findings"]:
                icon, colour = CAUSE_STYLE.get(f["cause"], ("⚪", "#999"))
                with st.container(border=True):
                    st.markdown(f"<span style='color:{colour};font-weight:700;font-size:1.1em'>{icon} {f['home']}: "
                                f"{f['label']}</span> &nbsp; · switch-offs: {f['trip_count']} · "
                                f"who can fix it: {f['who_fixes']}", unsafe_allow_html=True)
                    for o in f["observed"]:
                        st.markdown(f"`Observed` {o}")
                    for e in f["estimated"]:
                        st.markdown(f"`Estimated` {e}")

            with st.expander(f"🔧 Agent tool calls ({len(res.get('trace') or [])})"):
                if not res.get("trace"):
                    st.write("No tool calls (rule-based engine was used).")
                for i, t in enumerate(res.get("trace") or [], 1):
                    st.markdown(f"**{i}. {t['tool']}**({json.dumps(t['args'])})")
                    st.json(t["result"], expanded=False)
            with st.expander("✅ Cross-check: agent vs rule-based engine"):
                st.dataframe(pd.DataFrame(res["cross_check"]), use_container_width=True, hide_index=True)
            with st.expander("All switch-off events"):
                trips = pd.DataFrame([{k: v for k, v in t.items() if k not in ("observed", "estimated", "energy")}
                                      | {"kwh_est": t["energy"]["kwh"]} for t in res["trips"]])
                st.dataframe(trips, use_container_width=True, hide_index=True)
            fdf = pd.DataFrame([{**f, "observed": " | ".join(f["observed"]), "estimated": " | ".join(f["estimated"])}
                                for f in res["findings"]])
            st.download_button("⬇️ Download findings (CSV)", fdf.to_csv(index=False), "findings.csv", "text/csv")

# ------------------------------------------------------------------ Reports
with tab_rep:
    res = st.session_state.get("result")
    if not res:
        st.info("Run the investigation in the Detective tab first.")
    else:
        st.subheader("Homeowner notes")
        c1, c2 = st.columns([1, 2])
        h = c1.selectbox("Home", [f["home"] for f in res["findings"]], key="report_home")
        lang = c2.radio("Language", list(LANGS), format_func=LANGS.get, horizontal=True)
        f = next(x for x in res["findings"] if x["home"] == h)
        with st.spinner("Writing note..."):
            text, src = homeowner_note(f, lang, bool(meta.get("synthetic")))
        st.caption(SOURCE_BADGE.get(src, src) + ("" if lang == "en" else " · to be checked by a native speaker"))
        st.text_area("Note", text, height=220)

        st.subheader("Distributor evidence report")
        report = distributor_report(res, meta)
        with st.container(border=True, height=420):
            st.markdown(report)
        st.download_button("⬇️ Download report (Markdown)", report, "feeder_detective_report.md", "text/markdown")
