"""Upload step logic: keep uploaded files in session state, read them one by one, and add
reviewed data to the street. Gemini is only called from read_home (a button press)."""
from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

from feeder import config
from feeder.reader import extraction_summary, read_screenshot, screenshot_to_frames
from ui import state

MAX_BYTES = 10 * 1024 * 1024
IMAGE_MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
SOURCE_LABEL = {
    "cache": "Cached Gemini answer",
    "gemini": "Live Gemini",
    "mock": "Offline sample answer (no Gemini key)",
    "csv": "Read directly from CSV",
}


# ------------------------------------------------------------------ files
def files(home: str) -> dict:
    return st.session_state.files.get(home, {})


def uploader_key(home: str) -> str:
    n = st.session_state.uploader_rev.get(home, 0)
    return f"w_upload_{state.rev()}_{home}_{n}"


def stale_reads(old: dict, new: dict) -> set[str]:
    """Names of files that were uploaded again with different contents."""
    return {name for name, entry in new.items() if name in old and old[name]["bytes"] != entry["bytes"]}


def _store_files(home: str, new: dict) -> None:
    """Remember files for one home. A file uploaded again with new contents is read again."""
    old = files(home)
    stale = stale_reads(old, new)
    st.session_state.files = {**st.session_state.files, home: {**old, **new}}
    if stale:
        kept = {n: r for n, r in st.session_state.extractions.get(home, {}).items() if n not in stale}
        st.session_state.extractions = {**st.session_state.extractions, home: kept}


@state.safe_callback("upload files")
def on_upload(home: str) -> None:
    """File uploader callback: remember the files so they survive moving between steps."""
    picked = st.session_state.get(uploader_key(home)) or []
    _store_files(home, {f.name: {"bytes": f.getvalue(), "type": f.type} for f in picked})


@state.safe_callback("clear files")
def clear_files(home: str) -> None:
    st.session_state.files = {k: v for k, v in st.session_state.files.items() if k != home}
    st.session_state.extractions = {k: v for k, v in st.session_state.extractions.items() if k != home}
    st.session_state.uploader_rev = {**st.session_state.uploader_rev,
                                     home: st.session_state.uploader_rev.get(home, 0) + 1}


def demo_screenshots(home: str) -> list[Path]:
    folder = config.SAMPLE_DIR / "screenshots"
    if not state.is_synthetic() or not folder.exists():
        return []
    return sorted(p for p in folder.glob(f"{home}_*") if p.suffix.lower() in IMAGE_MIME)


@state.safe_callback("add demo screenshots")
def add_demo_screenshots(home: str) -> None:
    """Button callback: attach the synthetic demo screenshots for one home."""
    _store_files(home, {p.name: {"bytes": p.read_bytes(), "type": IMAGE_MIME[p.suffix.lower()]}
                        for p in demo_screenshots(home)})


# ------------------------------------------------------------------ reading
def _record(kind: str, **fields) -> dict:
    base = {"kind": kind, "src": None, "data": None, "csv": None, "warnings": [], "summary": None,
            "error": None, "added": False}
    return {**base, **fields}


def read_file(home: str, name: str, entry: dict) -> dict:
    """Read one file. Never raises: problems come back as a record with a friendly 'error'."""
    suffix = Path(name).suffix.lower()
    kind = "csv" if suffix == ".csv" else "image"
    try:
        if len(entry["bytes"]) > MAX_BYTES:
            return _record(kind, error="This file is larger than 10 MB. Please upload a smaller one.")
        if kind == "csv":
            return _read_csv_file(home, entry["bytes"])
        mime = entry.get("type") or IMAGE_MIME.get(suffix)
        if mime not in IMAGE_MIME.values():
            return _record(kind, error="Unsupported file type. Use PNG, JPG or WEBP screenshots, or a CSV export.")
        data, src = read_screenshot(entry["bytes"], mime)
        if not isinstance(data, dict):
            return _record(kind, error="Gemini returned an answer we could not use. Please try again.")
        return _record(kind, src=src, data=data, summary=extraction_summary(data))
    except Exception as exc:  # noqa: BLE001 - one bad file must not stop the others
        state.remember_error(f"read {name}", exc)
        if kind == "csv":
            return _record(kind, error="This CSV could not be read. Check that it is a comma separated "
                                       "export with a time column.")
        return _record(kind, error="Gemini could not read this screenshot right now. Try again in a moment, "
                                   "or upload a CSV export instead.")


def _read_csv_file(home: str, file_bytes: bytes) -> dict:
    df, warnings = state.cached_read_csv(file_bytes, home)
    if df.empty:
        return _record("csv", warnings=warnings, error="No rows with a readable time were found in this CSV.")
    summary = {"readings": len(df), "alarms": 0, "method": "read from text",
               "confidence": "medium" if warnings else "high"}
    return _record("csv", src="csv", csv=df, warnings=warnings, summary=summary)


def read_home(home: str, progress=None) -> int:
    """Read every stored file of one home that has not been read yet. Returns files read."""
    done = dict(st.session_state.extractions.get(home, {}))
    todo = [(n, e) for n, e in files(home).items() if n not in done or done[n].get("error")]
    for i, (name, entry) in enumerate(todo, 1):
        if progress is not None:
            progress(name, i, len(todo))
        done[name] = read_file(home, name, entry)
        st.session_state.extractions = {**st.session_state.extractions, home: done}
    return len(todo)


def pending_count(home: str) -> int:
    done = st.session_state.extractions.get(home, {})
    return sum(1 for n in files(home) if n not in done or done[n].get("error"))


# ------------------------------------------------------------------ adding to the street
def with_time(df: pd.DataFrame) -> pd.DataFrame:
    """Drop rows without a time, such as empty rows added in the review editor."""
    if df.empty or "time" not in df.columns:
        return df
    t = df["time"].astype("string").str.strip()
    return df[t.notna() & (t != "")]


def _dated(df: pd.DataFrame | None) -> pd.DataFrame | None:
    """Drop rows whose time could not be read."""
    if df is None or df.empty or "timestamp" not in df.columns:
        return df
    return df.dropna(subset=["timestamp"])


def add_to_street(home: str, name: str, readings: pd.DataFrame, alarms: pd.DataFrame,
                  day: date | None) -> tuple[bool, str]:
    """Add reviewed rows from one file to the street. Returns (ok, message)."""
    rec = st.session_state.extractions[home][name]
    try:
        if rec["kind"] == "csv":
            rd, al = readings.assign(home=home), None
        else:
            fixed = {**rec["data"], "readings": with_time(readings).to_dict("records"),
                     "alarms": with_time(alarms).to_dict("records")}
            fallback = day.isoformat() if day else state.meta().get("date")
            if not (fixed.get("date") or fallback):
                return False, "Pick the date shown in the data first."
            rd, al = screenshot_to_frames(fixed, home, fallback)
            rd = _dated(rd.drop(columns="estimated", errors="ignore"))
            al = _dated(al)
        if rd.empty and (al is None or al.empty):
            return False, "No rows with a readable time were found. Write times as HH:MM."
        state.add_to_timeline(rd, al)
    except Exception as exc:  # noqa: BLE001
        state.remember_error(f"add {name}", exc)
        return False, "These rows could not be added. Check the times are written as HH:MM."
    updated = {**rec, "added": True}
    st.session_state.extractions = {**st.session_state.extractions,
                                    home: {**st.session_state.extractions[home], name: updated}}
    n_al = 0 if al is None else len(al)
    return True, f"Added {len(rd)} readings and {n_al} alarms to {home}."
