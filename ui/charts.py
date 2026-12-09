"""Plotly figures: the street diagram, the voltage chart and the solar output chart."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from ui.styles import AMBER, BORDER, GREY, GRID, HOME_RAMP, MUTED, RED, SURFACE, TEXT

FONT = dict(family="Inter, Segoe UI, sans-serif", size=14, color=TEXT)
PLOT_CONFIG = {"displaylogo": False, "modeBarButtonsToRemove": ["lasso2d", "select2d", "autoScale2d"]}
STATIC_CONFIG = {"displayModeBar": False, "staticPlot": False}
PHONE_CONFIG = {"displayModeBar": False, "scrollZoom": False}  # no toolbar over a small chart
# phones: short charts, legend under the plot, few time ticks, and no drag-to-zoom, so a finger on a
# chart scrolls the page and a tap shows the values at that time
PHONE_CHART = {"height": {"voltage": 300, "power": 340}, "nticks": 4}
# Street diagram sizes. Phones fit six houses in about 330 px: smaller text, houses moved right
# so "Transformer" clears the first one, and every other house's label one row lower.
DIAGRAM_SIZES = {
    "desktop": {"height": 270, "code": 15, "note": 12, "shift": 0.0, "stagger": 0.0, "bottom": -0.72,
                "left": -0.7, "unit": " V", "far_end": "Far end of the line →"},
    "phone": {"height": 240, "code": 12, "note": 10, "shift": 0.6, "stagger": 0.42, "bottom": -1.15,
              "left": -1.0, "unit": "", "far_end": "Far end →"},
}
SYNTHETIC_BADGE = dict(text="Synthetic demo data", xref="paper", yref="paper", x=1, y=1.0, xanchor="right",
                       yanchor="bottom", showarrow=False, font=dict(size=12, color="#8A5300"), bgcolor="#FDF1DC",
                       borderpad=4)


def home_colours(order: list[str]) -> dict[str, str]:
    """Colour follows the home's place on the line (light near the transformer, dark at the far end)."""
    n = len(HOME_RAMP)
    if len(order) <= n:
        start = n - len(order)  # use the darker end when there are fewer homes
        return {h: HOME_RAMP[start + i] for i, h in enumerate(order)}
    return {h: HOME_RAMP[min(i * n // len(order), n - 1)] for i, h in enumerate(order)}


def _base_layout(fig: go.Figure, height: int, synthetic: bool, compact: bool = False) -> go.Figure:
    fig.update_layout(
        height=height, paper_bgcolor=SURFACE, plot_bgcolor=SURFACE, font=FONT,
        margin=dict(l=64, r=24, t=48, b=40), hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, title_text="", font=dict(size=13)),
        hoverlabel=dict(bgcolor=SURFACE, bordercolor=BORDER, font=dict(color=TEXT)),
    )
    fig.update_xaxes(showgrid=True, gridcolor=GRID, linecolor=BORDER, tickformat="%H:%M", zeroline=False)
    fig.update_yaxes(showgrid=True, gridcolor=GRID, linecolor=BORDER, zeroline=False)
    if compact:
        fig.update_layout(font_size=12, margin=dict(l=46, r=8, t=30, b=8), dragmode=False,
                          legend=dict(yanchor="top", y=-0.16, font=dict(size=11)))
        fig.update_xaxes(nticks=PHONE_CHART["nticks"], fixedrange=True)
        fig.update_yaxes(fixedrange=True, title_font_size=11)
    if synthetic:
        fig.add_annotation(**SYNTHETIC_BADGE)
    return fig


# ------------------------------------------------------------------ street diagram
def _house_positions(homes: list[dict], shift: float) -> dict[str, float]:
    """x of each house: its position from the transformer; homes without one go at the far end."""
    last = max([h.get("position") or 0 for h in homes] + [0])
    xs = {}
    for h in homes:
        if h.get("position") is None:
            last += 1
        xs[h["code"]] = (h.get("position") if h.get("position") is not None else last) + shift
    return xs


def _house_shapes(x: float, colour: str) -> list[dict]:
    return [
        dict(type="line", x0=x, x1=x, y0=0, y1=0.42, line=dict(color=GREY, width=2)),
        dict(type="rect", x0=x - 0.28, x1=x + 0.28, y0=0.42, y1=0.92, fillcolor=colour,
             line=dict(color=SURFACE, width=2)),
        dict(type="path", path=f"M {x - 0.36},0.92 L {x},1.22 L {x + 0.36},0.92 Z",
             fillcolor=colour, line=dict(color=SURFACE, width=2)),
    ]


def _house_hover(h: dict, label: str, v: float | None) -> str:
    return (f"<b>{h['code']}</b><br>Position {h.get('position') or '?'} from transformer"
            f"<br>System size {h.get('capacity_kw') or '?'} kW"
            + (f"<br>{label.replace('<br>', ' ')}" if label else "")
            + (f"<br>Highest voltage {v:.1f} V" if v else ""))


def street_diagram(homes: list[dict], status: dict[str, tuple[str, str]] | None = None,
                   max_voltage: dict[str, float | None] | None = None, compact: bool = False) -> go.Figure:
    """Transformer on the left, the power line, and one house per home placed by position.
    `status` maps home -> (colour, label); without it every house is grey (not analysed yet).
    compact is the phone version: smaller text, and the labels of every other house sit lower
    so neighbours never overlap. Labels are text under each house, so nothing needs a hover."""
    size = DIAGRAM_SIZES["phone" if compact else "desktop"]
    status, max_voltage = status or {}, max_voltage or {}
    xs = _house_positions(homes, size["shift"])
    right = max(list(xs.values()) + [1]) + 2.0
    shapes = [
        dict(type="line", x0=0.35, x1=right, y0=0, y1=0, line=dict(color=GREY, width=3)),
        dict(type="rect", x0=-0.38, x1=0.38, y0=-0.3, y1=0.3, fillcolor="#5F5E5A", line=dict(color="#5F5E5A")),
    ]
    annotations = [
        dict(x=0, y=0, text="<b>T</b>", showarrow=False, font=dict(color="white", size=size["code"] + 1)),
        dict(x=0, y=0.42, text="Transformer", showarrow=False, yanchor="bottom",
             font=dict(color=MUTED, size=size["note"] + 1)),
        dict(x=right, y=0.06, text=size["far_end"], showarrow=False, xanchor="right",
             yanchor="bottom", font=dict(color=MUTED, size=size["note"])),
    ]
    hx, hy, htext = [], [], []
    for i, h in enumerate(sorted(homes, key=lambda h: xs[h["code"]])):
        code, x = h["code"], xs[h["code"]]
        colour, label = status.get(code, (GREY, ""))
        shapes += _house_shapes(x, colour)
        annotations.append(dict(x=x, y=0.67, text=f"<b>{code}</b>", showarrow=False,
                                font=dict(color="white", size=size["code"])))
        v = max_voltage.get(code)
        volts = f"<span style='color:{MUTED}'>{v:.1f}{size['unit']}</span>" if v else ""
        lines = [part for part in (f"<b>{label}</b>" if label else "", volts) if part]
        if lines:
            annotations.append(dict(x=x, y=-0.12 - (size["stagger"] if i % 2 else 0), text="<br>".join(lines),
                                    showarrow=False, yanchor="top", font=dict(color=TEXT, size=size["note"])))
        hx.append(x)
        hy.append(0.67)
        htext.append(_house_hover(h, label, v))
    fig = go.Figure(go.Scatter(x=hx, y=hy, mode="markers", marker=dict(size=40, opacity=0),
                               hovertext=htext, hoverinfo="text", showlegend=False))
    fig.update_layout(shapes=shapes, annotations=annotations, height=size["height"], paper_bgcolor=SURFACE,
                      plot_bgcolor=SURFACE, margin=dict(l=6, r=6, t=6, b=6), font=FONT,
                      hoverlabel=dict(bgcolor=SURFACE, bordercolor=BORDER, font=dict(color=TEXT)))
    fig.update_xaxes(visible=False, range=[size["left"], right + 0.2], fixedrange=True)
    fig.update_yaxes(visible=False, range=[size["bottom"], 1.28], fixedrange=True)
    return fig


# ------------------------------------------------------------------ timeline charts
def voltage_chart(tl: pd.DataFrame, order: list[str], upper: float, synthetic: bool,
                  compact: bool = False) -> go.Figure:
    """Voltage per home, the upper limit as a dashed amber line, red x where inverters switched off."""
    colours = home_colours(order)
    fig = go.Figure()
    for h in order:
        g = tl[tl["home"] == h]
        if g.empty:
            continue
        fig.add_trace(go.Scatter(x=g["timestamp"], y=g["voltage_v"], name=h, mode="lines",
                                 line=dict(color=colours[h], width=2), connectgaps=False,
                                 hovertemplate=f"{h}: %{{y:.1f}} V<extra></extra>"))
    starts = _trip_starts(tl)
    if not starts.empty:
        fig.add_trace(go.Scatter(
            x=starts["timestamp"], y=starts["voltage_v"], mode="markers", name="Switched off",
            marker=dict(symbol="x-thin", size=12 if compact else 16, color=RED, line=dict(width=3, color=RED)),
            customdata=starts["home"],
            hovertemplate="%{customdata} switched off at %{y:.1f} V<extra></extra>"))
    fig.add_hline(y=upper, line=dict(color=AMBER, dash="dash", width=2),
                  annotation_text=f"Legal limit {upper:.1f} V", annotation_position="top left",
                  annotation_font=dict(color="#8A5300", size=11 if compact else 13))
    _base_layout(fig, PHONE_CHART["height"]["voltage"] if compact else 440, synthetic, compact)
    fig.update_yaxes(title_text="Voltage (V)")
    return fig


def power_chart(tl: pd.DataFrame, order: list[str], windows: list[dict], synthetic: bool,
                compact: bool = False) -> go.Figure:
    """Solar output per home, shaded while any home was switched off, with a per-home strip
    underneath showing exactly who was off and when."""
    colours = home_colours(order)
    strip = 0.34 if compact else 0.26  # the per-home strip needs a little more of a short phone chart
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[1 - strip, strip], vertical_spacing=0.06)
    for h in order:
        g = tl[tl["home"] == h]
        if g.empty:
            continue
        fig.add_trace(go.Scatter(x=g["timestamp"], y=g["power_kw"], name=h, mode="lines",
                                 line=dict(color=colours[h], width=2), connectgaps=False, legendgroup=h,
                                 hovertemplate=f"{h}: %{{y:.2f}} kW<extra></extra>"), 1, 1)
    for w in windows:
        fig.add_vrect(x0=w["start"], x1=w["end"], fillcolor=RED, opacity=0.07, line_width=0, row=1, col=1)
    _add_off_strip(fig, tl, order)
    _base_layout(fig, PHONE_CHART["height"]["power"] if compact else 480, synthetic, compact)
    fig.update_yaxes(title_text="Solar output (kW)", row=1, col=1)
    fig.update_yaxes(title_text="Off", row=2, col=1, showgrid=False, categoryorder="array",
                     categoryarray=list(reversed(order)), tickmode="array", tickvals=order,
                     tickfont=dict(size=9 if compact else 12))  # every home labelled, also when crowded
    return fig


def _trip_starts(tl: pd.DataFrame) -> pd.DataFrame:
    parts = []
    for _, g in tl.groupby("home"):
        g = g.sort_values("timestamp")
        tripped = g["tripped"].fillna(False).astype(bool)
        parts.append(g[tripped & ~tripped.shift(fill_value=False)])
    return pd.concat(parts) if parts else tl.iloc[0:0]


def _add_off_strip(fig: go.Figure, tl: pd.DataFrame, order: list[str]) -> None:
    """One row per home; a thick red segment for every 5-minute interval it was switched off."""
    xs, ys = [], []
    step = pd.Timedelta(minutes=5)
    for h in order:
        g = tl[(tl["home"] == h) & tl["tripped"].fillna(False).astype(bool)]
        for ts in g["timestamp"]:
            xs += [ts, ts + step, None]
            ys += [h, h, None]
    # Keep every home on the axis even if it never switched off
    fig.add_trace(go.Scatter(x=[tl["timestamp"].min()] * len(order), y=order, mode="markers",
                             marker=dict(size=0.1, color=SURFACE), showlegend=False, hoverinfo="skip"), 2, 1)
    if xs:
        fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", line=dict(color=RED, width=9), name="Switched off",
                                 hoverinfo="skip"), 2, 1)
