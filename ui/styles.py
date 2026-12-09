"""Colours and the one small stylesheet. Colour meaning is the same everywhere:
teal = running / observed, red = tripped / street voltage, amber = warning / estimated /
settings suspect, blue = AI actions, grey = neutral structure."""
from __future__ import annotations

import streamlit as st

TEAL = "#1D9E75"
RED = "#E24B4A"
AMBER = "#EF9F27"
BLUE = "#378ADD"
GREY = "#888780"
TEXT = "#1F1F1F"
MUTED = "#5F5E5A"
BORDER = "#E4E2DA"
SURFACE = "#FFFFFF"
GRID = "#EEEDE8"

# Home lines: one slate hue, light (near the transformer) to dark (far end of the line).
# Validated as an ordinal ramp on white (monotone lightness, visible steps, light end >= 2:1).
HOME_RAMP = ["#8E9CC4", "#7282B3", "#5A6AA0", "#45558B", "#324273", "#22305A"]

CAUSE_COLOUR = {
    "street_voltage": RED,
    "inverter_settings": AMBER,
    "insufficient_evidence": GREY,
    "no_trips": TEAL,
}
NOTE_FONTS = "'Nirmala UI', 'Iskoola Pota', 'Latha', 'Noto Sans Sinhala', 'Noto Sans Tamil', sans-serif"

_CSS = f"""
<style>
.block-container {{ padding-top: 1.2rem; padding-bottom: 3rem; max-width: 1480px; }}
h1, h2, h3 {{ letter-spacing: -0.01em; }}
[data-testid="stSidebar"] {{ border-right: 1px solid {BORDER}; }}

/* Cards: any container whose key starts with "card" */
[class*="st-key-card"] {{
  background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 12px; padding: 18px 20px;
}}
[class*="st-key-card-cause-street_voltage"] {{ border-left: 5px solid {RED}; }}
[class*="st-key-card-cause-inverter_settings"] {{ border-left: 5px solid {AMBER}; }}
[class*="st-key-card-cause-no_trips"] {{ border-left: 5px solid {TEAL}; }}
[class*="st-key-card-cause-insufficient_evidence"] {{ border-left: 5px solid {GREY}; }}
[class*="st-key-card-summary"] {{ border-left: 5px solid {BLUE}; }}
[class*="st-key-card-report"] {{ padding: 28px 36px; }}
[class*="st-key-card-report"] h1 {{ font-size: 1.6rem; }}
[class*="st-key-card-report"] h2 {{ font-size: 1.2rem; margin-top: 0.6rem; }}

/* Header */
.fd-header {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 16px;
  margin-bottom: 4px; }}
.fd-title {{ font-size: 2.1rem; font-weight: 700; line-height: 1.15; margin: 0; color: {TEXT}; }}
.fd-subtitle {{ color: {MUTED}; font-size: 1.05rem; margin-top: 4px; }}
.fd-pills {{ display: flex; gap: 8px; flex-wrap: wrap; justify-content: flex-end; padding-top: 6px; }}

/* Pills, chips and badges */
.fd-pill {{ display: inline-flex; align-items: center; gap: 6px; border-radius: 999px; padding: 4px 12px;
  font-size: 0.85rem; font-weight: 600; border: 1px solid transparent; white-space: nowrap; }}
.fd-pill::before {{ content: ""; width: 8px; height: 8px; border-radius: 50%; background: currentColor; }}
.fd-pill--blue {{ color: #1F5F9E; background: #E6F0FA; border-color: #C5DDF4; }}
.fd-pill--grey {{ color: #55544F; background: #EFEEEA; border-color: #DEDCD4; }}
.fd-pill--amber {{ color: #8A5300; background: #FDF1DC; border-color: #F6D9A6; }}
.fd-pill--teal {{ color: #11694F; background: #E1F4EE; border-color: #B5E3D4; }}
.fd-chip {{ display: inline-block; border-radius: 8px; padding: 2px 10px; margin: 0 6px 6px 0;
  font-weight: 700; font-size: 0.95rem; background: #F1F0EC; border: 1px solid {BORDER}; color: {TEXT}; }}
.fd-badge {{ display: inline-block; border-radius: 6px; padding: 1px 8px; margin-right: 8px;
  font-size: 0.72rem; font-weight: 700; letter-spacing: 0.04em; vertical-align: 2px; }}
.fd-badge--observed {{ background: #E1F4EE; color: #0E5A43; border: 1px solid #B5E3D4; }}
.fd-badge--estimated {{ background: #FDF1DC; color: #7A4A00; border: 1px solid #F6D9A6; }}
.fd-badge--ai {{ background: #E6F0FA; color: #1F5F9E; border: 1px solid #C5DDF4; }}
.fd-evidence {{ margin: 6px 0; line-height: 1.5; }}
.fd-file {{ border-top: 1px solid {BORDER}; padding: 8px 0; line-height: 1.4; }}
.fd-file b {{ display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
.fd-file-error {{ color: #A93231; font-size: 0.9rem; }}
.fd-muted {{ color: {MUTED}; font-size: 0.9rem; }}
.fd-small {{ color: {GREY}; font-size: 0.82rem; }}
.fd-card-title {{ font-size: 1.2rem; font-weight: 700; margin: 0 0 8px 0; }}
.fd-section {{ font-size: 0.78rem; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase;
  color: {MUTED}; margin: 12px 0 4px 0; }}

/* Stepper progress bar */
.fd-steps {{ display: grid; grid-template-columns: repeat(5, 1fr); gap: 6px; margin: 2px 0 14px 0; }}
.fd-steps span {{ height: 5px; border-radius: 3px; background: {BORDER}; }}
.fd-steps span.done {{ background: {TEAL}; }}
.fd-steps span.current {{ background: {BLUE}; }}

/* Metric cards */
.fd-metrics {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin: 4px 0 12px 0; }}
.fd-metric {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 12px; padding: 16px 20px; }}
.fd-metric .label {{ color: {MUTED}; font-size: 0.9rem; }}
.fd-metric .value {{ font-size: 2.1rem; font-weight: 700; line-height: 1.2; color: {TEXT}; }}
.fd-metric .hint {{ color: {GREY}; font-size: 0.82rem; }}
.fd-metric.red {{ border-top: 4px solid {RED}; }}
.fd-metric.amber {{ border-top: 4px solid {AMBER}; }}
.fd-metric.teal {{ border-top: 4px solid {TEAL}; }}
.fd-metric.grey {{ border-top: 4px solid {GREY}; }}

/* Diagram legend */
.fd-legend {{ display: flex; gap: 18px; flex-wrap: wrap; font-size: 0.88rem; color: {MUTED}; }}
.fd-legend i {{ display: inline-block; width: 12px; height: 12px; border-radius: 3px; margin-right: 6px;
  vertical-align: -1px; }}

/* Homeowner notes */
.fd-note {{ font-family: {NOTE_FONTS}; font-size: 1.15rem; line-height: 1.75;
  color: {TEXT}; }}

/* Bigger primary buttons for AI actions */
[class*="st-key-ai-"] button {{ min-height: 3rem; font-size: 1.05rem; font-weight: 600; }}
</style>
"""


def inject_css() -> None:
    """Add the stylesheet to the page. Call once at the top of every run."""
    st.html(_CSS)
