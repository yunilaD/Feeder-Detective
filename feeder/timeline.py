"""Load a street folder and put every home on one 5-minute clock.

Street folder layout:
    street.json            metadata (homes, positions, capacity, synthetic flag)
    H1.csv                 timestamp, voltage_v, power_kw, status
    H1_alarms.csv          timestamp, message, code      (optional)
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from . import config

READING_COLS = ["home", "timestamp", "voltage_v", "power_kw", "status"]
ALARM_COLS = ["home", "timestamp", "message", "code"]


def empty_readings() -> pd.DataFrame:
    return pd.DataFrame(columns=READING_COLS)


def empty_alarms() -> pd.DataFrame:
    return pd.DataFrame(columns=ALARM_COLS)


def load_street(folder: Path | str) -> dict:
    folder = Path(folder)
    meta = json.loads((folder / "street.json").read_text(encoding="utf-8"))
    readings, alarms = [], []
    for home in meta["homes"]:
        code = home["code"]
        f = folder / f"{code}.csv"
        if f.exists():
            df = pd.read_csv(f)
            df["home"] = code
            readings.append(df)
        a = folder / f"{code}_alarms.csv"
        if a.exists():
            ad = pd.read_csv(a)
            if not ad.empty:
                ad["home"] = code
                alarms.append(ad)
    r = pd.concat(readings, ignore_index=True) if readings else empty_readings()
    al = pd.concat(alarms, ignore_index=True) if alarms else empty_alarms()
    return {"meta": meta, "readings": normalise_readings(r), "alarms": normalise_alarms(al)}


def normalise_readings(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for c in READING_COLS:
        if c not in df.columns:
            df[c] = None
    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
    df["voltage_v"] = pd.to_numeric(df["voltage_v"], errors="coerce")
    df["power_kw"] = pd.to_numeric(df["power_kw"], errors="coerce")
    df["status"] = df["status"].astype("string").str.lower()
    return df.dropna(subset=["timestamp"])[READING_COLS]


def normalise_alarms(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for c in ALARM_COLS:
        if c not in df.columns:
            df[c] = None
    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
    return df.dropna(subset=["timestamp"])[ALARM_COLS]


def build_timeline(readings: pd.DataFrame, meta: dict) -> pd.DataFrame:
    """Resample each home onto a shared 5-minute grid. Gaps stay as gaps (no invented readings).
    Adds a boolean 'tripped' column."""
    if readings.empty:
        return pd.DataFrame(columns=READING_COLS + ["tripped"])
    caps = {h["code"]: h.get("capacity_kw") for h in meta.get("homes", [])}
    freq = f"{config.INTERVAL_MIN}min"
    parts = []
    for home, g in readings.groupby("home"):
        g = g.sort_values("timestamp").set_index("timestamp")
        num = g[["voltage_v", "power_kw"]].resample(freq).mean()
        status = g["status"].resample(freq).last()
        out = num.join(status).reset_index()
        out["home"] = home
        out["tripped"] = _detect_trips(out, caps.get(home))
        parts.append(out)
    tl = pd.concat(parts, ignore_index=True)
    return tl[READING_COLS + ["tripped"]].sort_values(["timestamp", "home"]).reset_index(drop=True)


def _detect_trips(g: pd.DataFrame, capacity_kw: float | None) -> pd.Series:
    """Use the inverter's own status when available; otherwise infer from a sudden drop in
    daytime power (to ~0 while it was clearly producing just before)."""
    status = g["status"].fillna("")
    if status.str.len().gt(0).any():
        return status.isin(["tripped", "fault", "off", "offline", "error"])
    cap = capacity_kw or max(g["power_kw"].max(skipna=True) or 1.0, 1.0)
    hour = g["timestamp"].dt.hour
    daytime = (hour >= 9) & (hour < 15)
    tripped = []
    prev_tripped = False
    prev_p = 0.0
    for p, day in zip(g["power_kw"].fillna(-1), daytime):
        if p < 0:
            tripped.append(False)
            prev_tripped = False
            continue
        if prev_tripped:
            now = p <= 0.10 * cap
        else:
            now = bool(day) and p <= 0.05 * cap and prev_p >= 0.20 * cap
        tripped.append(now)
        prev_tripped = now
        prev_p = p
    return pd.Series(tripped, index=g.index)


def merge_readings(existing: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame:
    """Add new readings. For the same home+timestamp, values in `new` win, but a value missing
    in `new` keeps the existing one, so a power-only screenshot never erases CSV voltages."""
    new = normalise_readings(new)
    if existing is None or existing.empty:
        return new
    if new.empty:
        return existing.copy()
    key = ["home", "timestamp"]
    old = normalise_readings(existing).drop_duplicates(subset=key, keep="last").set_index(key)
    upd = new.drop_duplicates(subset=key, keep="last").set_index(key)
    merged = upd.combine_first(old).reset_index()
    return merged[READING_COLS].sort_values(key).reset_index(drop=True)
