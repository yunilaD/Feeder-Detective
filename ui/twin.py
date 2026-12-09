"""The 3D street digital twin and voltage landscape (street3d package) wired to the app's data.

street3d expects homes as {home_id, position, capacity_kw} and findings as {homes, likely_cause}.
This module converts ours, passes only the homes whose data the timeline uses, and applies the
voltage limit chosen in Settings. It reuses the session's timeline and never calls Gemini.
"""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from feeder import analysis
from street3d import render_street_3d, voltage_landscape_figure
from ui import state
from ui.charts import FONT, SYNTHETIC_BADGE

# our cause keys -> the keys street3d colours (amber ring for settings, tooltip text for both)
CAUSE_3D = {"inverter_settings": "settings_suspect", "street_voltage": "street_overvoltage"}
LANDSCAPE_CAMERA = dict(eye=dict(x=-1.7, y=-1.6, z=0.95), center=dict(x=0, y=0, z=-0.12))


def twin_homes(home_list: list[dict]) -> list[dict]:
    """Homes whose data the timeline uses, in street order, in the shape street3d expects."""
    included = state.included_codes(home_list)
    return [{"home_id": h["code"], "position": h.get("position"), "capacity_kw": h.get("capacity_kw")}
            for h in analysis.by_position(home_list) if h.get("code") in included]


def twin_findings(findings: list[dict] | None) -> list[dict] | None:
    """Per-home findings grouped by the causes street3d colours. Other causes are left out."""
    if findings is None:
        return None
    groups: dict[str, list[str]] = {}
    for f in findings:
        cause = CAUSE_3D.get(f.get("cause"))
        if cause:
            groups.setdefault(cause, []).append(f["home"])
    return [{"homes": homes, "likely_cause": cause} for cause, homes in groups.items()]


def _has_voltage(tl: pd.DataFrame, homes: list[dict], day: str) -> bool:
    codes = {h["home_id"] for h in homes}
    on_day = tl[(tl["timestamp"].dt.date.astype(str) == str(day)) & tl["home"].isin(codes)]
    return bool(on_day["voltage_v"].notna().any())


def landscape(tl: pd.DataFrame, homes: list[dict], day: str, limit: float, synthetic: bool,
              compact: bool = False) -> go.Figure | None:
    """The 3D voltage landscape for one day, with the app's font and the synthetic badge.
    compact is street3d's phone layout (shorter, no axis titles, its own camera).
    None when none of the homes has a voltage reading that day (power-only exports), as
    street3d cannot draw a surface without any voltage."""
    if not _has_voltage(tl, homes, day):
        return None
    fig = voltage_landscape_figure(tl, homes, day=day, limit_v=limit, compact=compact)
    if compact:
        fig.update_layout(font_family=FONT["family"], font_color=FONT["color"])
    else:
        # a slightly wider, lower camera than street3d's default keeps every axis title inside the frame
        fig.update_layout(font=FONT, scene_camera=LANDSCAPE_CAMERA)
    if synthetic:
        # the compact title has a second line under it: the badge goes to the bottom-left corner instead
        corner = dict(x=0, xanchor="left", y=0, yanchor="bottom") if compact else {}
        fig.add_annotation(**{**SYNTHETIC_BADGE, **corner})
    return fig


def street_twin(findings: list[dict] | None = None, height: int = 660) -> None:
    """Show the 3D street for the current street, coloured by findings when there are any."""
    render_street_3d(state.timeline(), twin_homes(state.meta().get("homes") or []),
                     findings=twin_findings(findings), limit_v=state.upper(),
                     synthetic=state.is_synthetic(), height=height)
