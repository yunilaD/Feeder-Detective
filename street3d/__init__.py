"""Feeder Detective 3D: a street digital twin and a 3D voltage landscape.

Drop this `street3d/` folder into the project (next to app.py) and call:

    from street3d import render_street_3d, voltage_landscape_figure

    render_street_3d(timeline, homes, findings=report["findings"], synthetic=True)
    st.plotly_chart(voltage_landscape_figure(timeline, day="2026-10-12"), width="stretch")

`timeline` is the street timeline DataFrame with (at least) these columns:
    home_id, timestamp, voltage_v, power_kw, tripped
`homes` is a list of dicts or a {home_id: dict} mapping with home_id, position, capacity_kw.

Works fully offline: three.js (MIT licence) is bundled in this folder.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Iterable, Optional, Union

import pandas as pd

__all__ = ["build_payload", "scene_html", "render_street_3d", "voltage_landscape_figure"]

_HERE = Path(__file__).resolve().parent
DEFAULT_LIMIT_V = 243.8  # 230 V + 6%, Sri Lanka statutory upper limit
NOMINAL_V = 230.0

_ALIASES = {
    "home_id": ["home_id", "home", "house", "id"],
    "timestamp": ["timestamp", "time", "datetime", "slot"],
    "voltage_v": ["voltage_v", "voltage", "grid_voltage", "v"],
    "power_kw": ["power_kw", "power", "output_kw", "p"],
    "tripped": ["tripped", "is_tripped", "off", "switched_off"],
}


def _normalise(timeline: pd.DataFrame) -> pd.DataFrame:
    cols = {c.lower(): c for c in timeline.columns}
    rename = {}
    for want, options in _ALIASES.items():
        for o in options:
            if o in cols:
                rename[cols[o]] = want
                break
    df = timeline.rename(columns=rename).copy()
    for need in ("home_id", "timestamp"):
        if need not in df.columns:
            raise ValueError(f"Timeline is missing a '{need}' column.")
    for opt in ("voltage_v", "power_kw"):
        if opt not in df.columns:
            df[opt] = None
    if "tripped" not in df.columns:
        df["tripped"] = False
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df["home_id"] = df["home_id"].astype(str)
    return df


def _homes_list(homes: Union[dict, Iterable[dict]]) -> list:
    items = list(homes.values()) if isinstance(homes, dict) else list(homes)
    out = []
    for i, h in enumerate(items):
        hid = str(h.get("home_id") or h.get("id") or f"H{i + 1}")
        pos = h.get("position")
        try:
            pos = int(pos)
        except (TypeError, ValueError):
            pos = i + 1
        try:
            cap = float(h.get("capacity_kw") or 0) or 3.0
        except (TypeError, ValueError):
            cap = 3.0
        consent = h.get("consent", True)
        if consent is False:
            continue
        out.append({"id": hid, "position": pos, "capacity_kw": round(cap, 1)})
    out.sort(key=lambda h: h["position"])
    return out


def _clean(x, nd=2):
    if x is None:
        return None
    try:
        f = float(x)
    except (TypeError, ValueError):
        return None
    if math.isnan(f) or math.isinf(f):
        return None
    return round(f, nd)


def build_payload(
    timeline: pd.DataFrame,
    homes: Union[dict, Iterable[dict]],
    findings: Optional[list] = None,
    limit_v: float = DEFAULT_LIMIT_V,
    synthetic: bool = False,
    autoplay: bool = True,
) -> dict:
    """Turn the street timeline into the JSON the 3D scene reads."""
    hl = _homes_list(homes)
    ids = {h["id"] for h in hl}
    df = _normalise(timeline)
    df = df[df["home_id"].isin(ids)]

    causes = {}
    for f in findings or []:
        cause = f.get("likely_cause")
        for hid in f.get("homes", []) or []:
            # settings_suspect wins over street_overvoltage for colouring a single home
            if cause == "settings_suspect" or hid not in causes:
                causes[str(hid)] = cause
    for h in hl:
        h["cause"] = causes.get(h["id"])

    days = []
    start_day = 0
    for d_i, (day, g) in enumerate(sorted(df.groupby(df["timestamp"].dt.date), key=lambda kv: kv[0])):
        slots = sorted(g["timestamp"].unique())
        times = [pd.Timestamp(s).strftime("%H:%M") for s in slots]
        v, p, off = {}, {}, {}
        for h in hl:
            hg = g[g["home_id"] == h["id"]].set_index("timestamp").reindex(slots)
            v[h["id"]] = [_clean(x, 1) for x in hg["voltage_v"].tolist()]
            p[h["id"]] = [_clean(x, 2) for x in hg["power_kw"].tolist()]
            off[h["id"]] = [bool(x) if x is not None and not (isinstance(x, float) and math.isnan(x)) else False for x in hg["tripped"].tolist()]
        days.append({"date": str(day), "times": times, "v": v, "p": p, "off": off})

    # open on the first day that has a switch-off, so the story starts straight away
    for i, d in enumerate(days):
        if any(any(s) for s in d["off"].values()):
            start_day = i
            break

    return {
        "limit": round(float(limit_v), 1),
        "nominal": NOMINAL_V,
        "homes": hl,
        "days": days,
        "start_day": start_day,
        "synthetic": bool(synthetic),
        "autoplay": bool(autoplay),
    }


def scene_html(payload: dict) -> str:
    """Return the full self-contained HTML page for the 3D scene."""
    html = (_HERE / "scene.html").read_text(encoding="utf-8")
    three = (_HERE / "three.min.js").read_text(encoding="utf-8")
    data = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    return html.replace("/*__THREE__*/", three).replace("/*__PAYLOAD__*/", data)


def render_street_3d(
    timeline: pd.DataFrame,
    homes: Union[dict, Iterable[dict]],
    findings: Optional[list] = None,
    limit_v: float = DEFAULT_LIMIT_V,
    synthetic: bool = False,
    height: int = 580,
    autoplay: bool = True,
) -> None:
    """Show the interactive 3D street inside a Streamlit page."""
    import streamlit as st

    payload = build_payload(timeline, homes, findings, limit_v, synthetic, autoplay)
    html = scene_html(payload)
    if hasattr(st, "iframe"):  # Streamlit 1.5x and newer
        st.iframe(html, height=height)
    else:  # older Streamlit
        import streamlit.components.v1 as components

        components.html(html, height=height, scrolling=False)


def voltage_landscape_figure(
    timeline: pd.DataFrame,
    homes: Union[dict, Iterable[dict], None] = None,
    day: Optional[str] = None,
    limit_v: float = DEFAULT_LIMIT_V,
    height: Optional[int] = None,
    compact: bool = False,
):
    """A 3D surface: x = time of day, y = home position along the street, z = voltage.
    A translucent red plane marks the legal limit; peaks that break through it are overvoltage."""
    import plotly.graph_objects as go

    df = _normalise(timeline)
    if homes is not None:
        order = [h["id"] for h in _homes_list(homes)]
    else:
        order = sorted(df["home_id"].unique())
    df = df[df["home_id"].isin(order)]
    if day is None:
        day = str(sorted(df["timestamp"].dt.date.unique())[0])
    g = df[df["timestamp"].dt.date.astype(str) == str(day)]
    pivot = (
        g.pivot_table(index="home_id", columns="timestamp", values="voltage_v", aggfunc="max")
        .reindex(order)
        .astype(float)
    )
    times = [pd.Timestamp(c).strftime("%H:%M") for c in pivot.columns]
    xs = list(range(len(times)))
    z = pivot.values
    zmin = float(min(NOMINAL_V - 4, pd.DataFrame(z).min().min()))
    zmax = float(max(limit_v + 3, pd.DataFrame(z).max().max()))

    def stop(v):
        return max(0.0, min(1.0, (v - zmin) / (zmax - zmin)))

    s_teal = stop(NOMINAL_V + 3)
    s_amber = max(s_teal + 0.01, stop(limit_v - 2.5))
    s_red = max(s_amber + 0.01, stop(limit_v))
    colorscale = [
        [0.0, "#378ADD"],
        [min(0.97, s_teal), "#1D9E75"],
        [min(0.98, s_amber), "#EF9F27"],
        [min(0.99, s_red), "#E24B4A"],
        [1.0, "#A32D2D"],
    ]
    surf = go.Surface(
        x=xs, y=list(range(1, len(order) + 1)), z=z,
        colorscale=colorscale, cmin=zmin, cmax=zmax,
        colorbar=dict(title="Volts", thickness=14, len=0.7),
        hovertemplate="Time %{customdata}<br>Home position %{y}<br>%{z:.1f} V<extra></extra>",
        customdata=[[t for t in times] for _ in order],
        name="Voltage",
    )
    plane = go.Surface(
        x=[xs[0], xs[-1]], y=[1, len(order)], z=[[limit_v, limit_v], [limit_v, limit_v]],
        colorscale=[[0, "#E24B4A"], [1, "#E24B4A"]], showscale=False, opacity=0.28,
        hovertemplate=f"Legal limit {limit_v} V<extra></extra>", name="Legal limit",
    )
    step = max(1, len(xs) // 8)
    fig = go.Figure([surf, plane])
    if compact:
        title = f"Voltage landscape {day}<br><sup>Peaks above the red sheet break the {limit_v} V limit</sup>"
    else:
        title = f"Voltage landscape, {day}: peaks above the red sheet break the {limit_v} V legal limit"
    fig.update_layout(
        title=dict(text=title, x=0.01, font=dict(size=13 if compact else 15)),
        height=height or (430 if compact else 560),
        margin=dict(l=0, r=0, t=54 if compact else 40, b=0),
        font=dict(size=11 if compact else 12),
        paper_bgcolor="white",
        scene=dict(
            xaxis=dict(title="Time of day", tickvals=xs[::step], ticktext=times[::step], backgroundcolor="#F7F6F2"),
            yaxis=dict(title="Home (1 = near transformer)", tickvals=list(range(1, len(order) + 1)), ticktext=order, backgroundcolor="#F7F6F2"),
            zaxis=dict(title="Volts", range=[zmin, zmax], backgroundcolor="#F7F6F2"),
            camera=dict(eye=dict(x=-1.15, y=-1.1, z=0.75) if compact else dict(x=-1.5, y=-1.4, z=0.8)),
            aspectratio=dict(x=1.2, y=1.0, z=0.7) if compact else dict(x=1.6, y=1.0, z=0.6),
        ),
    )
    if compact:
        fig.update_traces(selector=dict(name="Voltage"), colorbar=dict(title="V", thickness=8, len=0.5, x=0.98))
        fig.update_scenes(xaxis_title="", yaxis_title="", zaxis_title="")
    return fig
