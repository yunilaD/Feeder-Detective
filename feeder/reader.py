"""Read inverter data: screenshots (via Gemini vision) and CSV exports (directly).

Owner: B (AI engineer). Improve READER_PROMPT when real screenshots are misread.
"""
from __future__ import annotations

import io
from typing import Optional

import pandas as pd
from pydantic import BaseModel, Field

from . import gemini


# ---- Structured output schema (no default values: Gemini schemas don't support them)
class Reading(BaseModel):
    time: str = Field(description="Local time HH:MM")
    power_kw: Optional[float] = Field(description="AC output power in kW, null if not shown")
    voltage_v: Optional[float] = Field(description="Grid voltage in volts, null if not shown")
    estimated: bool = Field(description="True if read off a chart line rather than printed as a number")


class Alarm(BaseModel):
    time: str = Field(description="Local time HH:MM")
    message: str = Field(description="Alarm text exactly as shown, e.g. 'Grid overvoltage'")
    code: Optional[str] = Field(description="Alarm or fault code if shown")


class ScreenshotData(BaseModel):
    screen_type: str = Field(description="One of: power_curve, voltage_curve, alarm_list, table, other")
    inverter_brand: Optional[str] = Field(description="Brand or app name if visible")
    date: Optional[str] = Field(description="Date shown on screen as YYYY-MM-DD, null if not visible")
    readings: list[Reading]
    alarms: list[Alarm]
    notes: Optional[str] = Field(description="Anything unclear, cropped or uncertain")


READER_PROMPT = """You are reading a screenshot from a rooftop solar inverter app (any brand).
Extract the data into the JSON schema.

Rules:
- Power curves / voltage curves: give one reading every 15 minutes across the visible day
  (every 5 minutes around any sudden drop to zero). Mark these estimated=true because they are read off a chart.
- Tables or printed numbers: copy values exactly and mark estimated=false.
- Convert W to kW. Voltage is grid AC voltage in volts.
- Alarm / event lists: copy every alarm with its time, message and code.
- A sudden drop of power to zero in the middle of a sunny day is important: capture its start and end times precisely.
- Never invent values. If something is unreadable, leave it null and explain in notes.
- Use 24-hour local time HH:MM.
"""

MOCK_SCREENSHOT = {
    "screen_type": "power_curve",
    "inverter_brand": "MOCK (no Gemini key)",
    "date": "2026-10-12",
    "readings": [
        {"time": t, "power_kw": p, "voltage_v": None, "estimated": True}
        for t, p in [("08:00", 1.2), ("09:00", 2.4), ("10:00", 3.4), ("11:00", 4.1), ("11:30", 4.3),
                     ("11:45", 0.0), ("12:00", 0.0), ("12:15", 0.0), ("12:30", 4.3), ("13:00", 4.2),
                     ("14:00", 3.5), ("15:00", 2.5), ("16:00", 1.3)]
    ],
    "alarms": [{"time": "11:45", "message": "Grid overvoltage", "code": "F01"}],
    "notes": "Mock answer: add a GOOGLE_API_KEY to read real screenshots with Gemini.",
}


def read_screenshot(image_bytes: bytes, mime_type: str = "image/png") -> tuple[dict, str]:
    """Returns (ScreenshotData as dict, source)."""
    data, source = gemini.generate(READER_PROMPT, images=[(image_bytes, mime_type)],
                                   schema=ScreenshotData, kind="reader", mock=MOCK_SCREENSHOT)
    return data, source


_UNCLEAR_WORDS = ("unclear", "cropped", "uncertain", "unreadable", "blurry", "cut off", "not visible")
_CONFIDENCE_LEVELS = ("low", "medium", "high")


def extraction_summary(data: dict) -> dict:
    """Summarise one screenshot extraction for review: counts, how values were read, and a
    simple confidence label (high = printed values, medium = read off a chart, low = nothing
    usable). Notes that flag unclear or cropped parts lower the label one step."""
    readings = data.get("readings") or []
    alarms = data.get("alarms") or []
    from_chart = any(bool(r.get("estimated")) for r in readings)
    if not readings and not alarms:
        level = 0
    else:
        level = 1 if from_chart else 2
        notes = (data.get("notes") or "").lower()
        if any(w in notes for w in _UNCLEAR_WORDS):
            level = max(level - 1, 0)
    return {
        "readings": len(readings),
        "alarms": len(alarms),
        "method": "read from chart (estimated)" if from_chart else "read from text",
        "confidence": _CONFIDENCE_LEVELS[level],
    }


def screenshot_to_frames(data: dict, home: str, date: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Convert reader output into readings + alarms tables for one home."""
    day = data.get("date") or date
    r = pd.DataFrame(data.get("readings") or [])
    if not r.empty:
        r["timestamp"] = pd.to_datetime(day + " " + r["time"], errors="coerce")
        r["home"] = home
        r["status"] = pd.NA
        r = r[["home", "timestamp", "voltage_v", "power_kw", "status", "estimated"]]
    a = pd.DataFrame(data.get("alarms") or [])
    if not a.empty:
        a["timestamp"] = pd.to_datetime(day + " " + a["time"], errors="coerce")
        a["home"] = home
        a = a[["home", "timestamp", "message", "code"]]
    return r, a


# ---- CSV exports
_ALIASES = {
    "timestamp": ["timestamp", "time", "datetime", "date time", "date_time", "updated time", "local time"],
    "voltage_v": ["voltage_v", "voltage", "grid voltage", "vac", "uac", "ac voltage", "grid_voltage", "v_grid", "u_grid"],
    "power_kw": ["power_kw", "power", "pac", "ac power", "output power", "active power", "power(kw)", "power (kw)"],
    "status": ["status", "state", "inverter status", "work mode"],
}


def read_csv(file_bytes: bytes, home: str) -> tuple[pd.DataFrame, list[str]]:
    """Parse a CSV export with flexible column names. Returns (readings, warnings)."""
    warnings: list[str] = []
    df = pd.read_csv(io.BytesIO(file_bytes))
    lower = {c.lower().strip(): c for c in df.columns}
    out = pd.DataFrame()
    for target, names in _ALIASES.items():
        col = next((lower[n] for n in names if n in lower), None)
        if col is None:
            if target != "status":
                warnings.append(f"No '{target}' column found (looked for: {', '.join(names[:4])}...).")
            out[target] = pd.NA
        else:
            out[target] = df[col]
    out["timestamp"] = pd.to_datetime(out["timestamp"], errors="coerce")
    bad = int(out["timestamp"].isna().sum())
    if bad:
        warnings.append(f"{bad} row(s) had an unreadable timestamp and were skipped.")
    out["power_kw"] = pd.to_numeric(out["power_kw"], errors="coerce")
    if out["power_kw"].max(skipna=True) and out["power_kw"].max(skipna=True) > 100:
        out["power_kw"] = out["power_kw"] / 1000
        warnings.append("Power looked like watts; converted to kW.")
    out["voltage_v"] = pd.to_numeric(out["voltage_v"], errors="coerce")
    odd = out["voltage_v"].dropna()
    odd = odd[(odd < 150) | (odd > 300)]
    if len(odd):
        warnings.append(f"{len(odd)} voltage value(s) outside 150-300 V look implausible.")
    out["home"] = home
    return out.dropna(subset=["timestamp"]), warnings
