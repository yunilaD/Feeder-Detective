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
# Noto first (Android and most Linux), then the iOS, macOS and Windows fonts for Sinhala and Tamil
NOTE_FONTS = ("'Noto Sans Sinhala', 'Noto Sans Tamil', 'Sinhala Sangam MN', 'Tamil Sangam MN', "
              "'Nirmala UI', 'Iskoola Pota', 'Latha', sans-serif")
PHONE_MAX_PX = 640  # the phone layout applies at this width and below

_CSS = f"""
<style>
.block-container {{ padding-top: 1.2rem; padding-bottom: 3rem; max-width: 1480px; }}
h1, h2, h3 {{ letter-spacing: -0.01em; }}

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
/* Home card title on phones: no margins, so it lines up with the Remove button beside it */
.fd-hedit-title {{ margin: 0; }}
[class*="st-key-row-htitle-"] [data-testid="stMarkdownContainer"] {{ margin-bottom: 0; }}
.fd-summary {{ font-size: 1.25rem; font-weight: 600; line-height: 1.45; }}
.fd-section {{ font-size: 0.78rem; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase;
  color: {MUTED}; margin: 12px 0 4px 0; }}

/* Stepper progress bar */
.fd-steps {{ display: grid; grid-template-columns: repeat(5, 1fr); gap: 6px; margin: 2px 0 14px 0; }}
.fd-steps span {{ height: 5px; border-radius: 3px; background: {BORDER}; }}
.fd-steps span.done {{ background: {TEAL}; }}
.fd-steps span.current {{ background: {BLUE}; }}
.fd-phone-steps {{ display: none; margin: 2px 0 10px 0; }}
.fd-phone-step {{ font-weight: 700; font-size: 1.05rem; color: {TEXT}; margin-bottom: 6px; }}
.fd-phone-bar {{ height: 4px; border-radius: 2px; background: {BORDER}; overflow: hidden; }}
.fd-phone-bar span {{ display: block; height: 100%; background: {BLUE}; border-radius: 2px; }}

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

/* ---------------------------------------------------------------- phones (360 to 640 px) */
@media (max-width: {PHONE_MAX_PX}px) {{
  html {{ font-size: 16px; }}
  .block-container {{ padding: 0.6rem 12px 4rem 12px; }}
  [data-testid="stMarkdownContainer"] p, [data-testid="stMarkdownContainer"] li {{
    font-size: 15.5px; line-height: 1.55; }}
  [data-testid="stCaptionContainer"] {{ font-size: 13.5px; }}
  [data-testid="stMarkdownContainer"] h2 {{ font-size: 1.35rem; }}
  [data-testid="stMarkdownContainer"] h3 {{ font-size: 1.25rem; }}
  [data-testid="stMarkdownContainer"] h4 {{ font-size: 1.12rem; padding-top: 0.4rem; }}

  /* Touch-size buttons across the full width; 16px inputs so phones do not zoom in on focus */
  .stButton button, .stDownloadButton button, .stFormSubmitButton button {{ width: 100%; min-height: 44px; }}
  [class*="st-key-ai-"] button, [class*="st-key-next_"] button, [class*="st-key-back_"] button,
  [class*="st-key-top_demo"] button, [class*="st-key-land_demo"] button {{ min-height: 50px; }}
  /* long button labels wrap onto a second line instead of being cut off */
  .stButton button .stMarkdownEllipsis, .stButton button .stMarkdownEllipsis p,
  .stDownloadButton button .stMarkdownEllipsis, .stDownloadButton button .stMarkdownEllipsis p {{
    white-space: normal; text-overflow: clip; text-align: center; line-height: 1.25; }}
  input, textarea, select, [data-baseweb="select"] div {{ font-size: 16px !important; }}
  [data-testid="stButtonGroup"] button {{ min-height: 44px; }}

  /* Header: title, then the status pills under it */
  .fd-header {{ flex-direction: column; gap: 6px; }}
  .fd-title {{ font-size: 1.6rem; }}
  .fd-subtitle {{ font-size: 0.92rem; margin-top: 2px; }}
  .fd-pills {{ justify-content: flex-start; padding-top: 0; }}
  .fd-pill {{ font-size: 0.8rem; padding: 3px 10px; }}

  /* Cards: less padding; the 3D street gets almost the whole width */
  [class*="st-key-card"] {{ padding: 12px 12px 18px 12px; border-radius: 10px; }}
  [class*="st-key-card-report"] {{ padding: 12px; }}
  [class*="st-key-card-twin"] {{ padding: 4px; }}
  .fd-card-title {{ font-size: 1.1rem; }}
  .fd-summary {{ font-size: 1.05rem; }}

  /* Metric cards in a 2 x 2 grid */
  .fd-metrics {{ grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }}
  .fd-metric {{ padding: 10px 12px; }}
  .fd-metric .label {{ font-size: 0.82rem; }}
  .fd-metric .value {{ font-size: 1.5rem; }}

  /* Finding cards: badges and long evidence lines wrap inside the card */
  .fd-evidence {{ overflow-wrap: anywhere; }}
  .fd-badge {{ margin-bottom: 2px; }}
  .fd-legend {{ gap: 8px 14px; font-size: 0.82rem; padding-bottom: 6px; }}

  /* Steps: the compact "Step 2 of 5" line and progress bar replace the clickable step bar */
  .st-key-w_step_nav, .fd-steps {{ display: none; }}
  .fd-phone-steps {{ display: block; }}
  /* Back and Next side by side; the spacer column and an empty side give way */
  .st-key-row-step-nav [data-testid="stColumn"]:nth-child(2),
  .st-key-row-step-nav [data-testid="stColumn"]:not(:has(button)) {{ display: none; }}

  /* Rows that stay side by side on phones (containers keyed "row-...") */
  [class*="st-key-row-"] [data-testid="stHorizontalBlock"] {{ flex-wrap: nowrap; gap: 8px; }}
  [class*="st-key-row-"] [data-testid="stColumn"] {{ min-width: 0; }}

  /* Homeowner notes in large text */
  .fd-note {{ font-size: 1.25rem; line-height: 1.85; }}
}}
</style>
"""


def inject_css() -> None:
    """Add the stylesheet to the page. Call once at the top of every run."""
    st.html(_CSS)
