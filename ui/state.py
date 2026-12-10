"""Session state in one place: what is stored, what is cached, and what is cleared when inputs change.

Nothing here calls Gemini. Updates replace the street dict instead of editing it in place.
"""
from __future__ import annotations

import functools
import json
import logging
from pathlib import Path
from typing import Callable

import pandas as pd
import streamlit as st

from feeder import analysis, config
from feeder.reader import read_csv
from feeder.timeline import (build_timeline, empty_alarms, empty_readings, load_street, merge_readings,
                             normalise_alarms)

log = logging.getLogger("feeder.ui")

STEPS: tuple[str, ...] = ("Street", "Upload", "Timeline", "Investigate", "Reports")


def _defaults() -> dict:
    return {
        "step": "Street",
        "street": None,        # {"meta": dict, "readings": DataFrame, "alarms": DataFrame}
        "street_rev": 0,       # bumps when a new street is loaded; used in widget keys
        "data_rev": 0,         # bumps when readings are added; part of the timeline key
        "tl_cache": None,      # (key, timeline): built once per data change, reused by every step
        "files": {},           # home -> {file name -> {"bytes", "type"}}
        "uploader_rev": {},    # home -> int, bumps to empty a file uploader
        "extractions": {},     # home -> {file name -> record from ui.uploads.read_file}
        "dates": {},           # home -> date of the uploaded data
        "result": None,        # investigation result
        "run_log": [],         # lines shown in the investigation status box
        "notes": {},           # (home, lang) -> (text, source)
        "visited": set(),
        "flash": [],           # (kind, message) shown once on the next run
        "last_error": None,    # last unexpected error (for tests and debugging)
    }


def init_state() -> None:
    """Fill in any missing session keys. Safe to call on every run."""
    for key, value in _defaults().items():
        st.session_state.setdefault(key, value)
    st.session_state.setdefault("upper", config.UPPER_LIMIT_V)


# ------------------------------------------------------------------ reading state
def street() -> dict | None:
    return st.session_state.get("street")


def meta() -> dict:
    s = street()
    return s["meta"] if s else {}


def homes() -> list[dict]:
    """Homes ordered from the transformer."""
    return analysis.by_position(meta().get("homes") or [])


def is_synthetic() -> bool:
    return bool(meta().get("synthetic"))


def upper() -> float:
    return float(st.session_state.get("upper") or config.UPPER_LIMIT_V)


def rev() -> int:
    return int(st.session_state.get("street_rev", 0))


def flash(kind: str, message: str) -> None:
    """Queue a message for the next run (callbacks cannot draw in place)."""
    st.session_state.flash = [*st.session_state.get("flash", []), (kind, message)]


def remember_error(where: str, exc: BaseException) -> None:
    log.exception("Error in %s", where, exc_info=exc)
    st.session_state.last_error = f"{where}: {type(exc).__name__}: {exc}"


def safe_callback(where: str) -> Callable[[Callable[..., None]], Callable[..., None]]:
    """Decorator for widget callbacks: an unexpected error becomes a friendly message on the next run."""
    def wrap(fn: Callable[..., None]) -> Callable[..., None]:
        @functools.wraps(fn)
        def run(*args, **kwargs) -> None:
            try:
                fn(*args, **kwargs)
            except Exception as exc:  # noqa: BLE001 - shown as a friendly message
                remember_error(where, exc)
                flash("error", "That action did not work. Try again, or press Reset at the top of Step 1 to start over.")
        return run
    return wrap


# ------------------------------------------------------------------ consent
def included_codes(home_list: list[dict]) -> set[str]:
    """Homes whose data may be used: listed on the street, with consent ticked.
    Privacy by default: a home with no consent recorded (older street.json files) is left out,
    matching the unticked box the screens show for it."""
    return {h.get("code") for h in home_list if bool(h.get("consent"))}


def only_included(df: pd.DataFrame, home_list: list[dict]) -> pd.DataFrame:
    """Rows of homes whose data may be used. Returns the same frame when nothing is left out,
    so cached results and Gemini cache keys stay the same."""
    if df.empty or "home" not in df.columns:
        return df
    keep = df["home"].isin(included_codes(home_list))
    return df if keep.all() else df[keep].reset_index(drop=True)


def included_meta() -> dict:
    """The street as the analysis sees it: only homes whose data may be used, so a home without
    consent gets no finding, note or download row. The same dict when every home is included,
    so cached results and Gemini cache keys stay the same."""
    m = meta()
    home_list = m.get("homes") or []
    keep = included_codes(home_list)
    if all(h.get("code") in keep for h in home_list):
        return m
    return {**m, "homes": [h for h in home_list if h.get("code") in keep]}


def left_out_homes() -> list[str]:
    """Homes that have stored data which is not used (consent unticked or home removed)."""
    s = street()
    if s is None or s["readings"].empty:
        return []
    return sorted(set(s["readings"]["home"]) - included_codes(s["meta"].get("homes") or []))


# ------------------------------------------------------------------ cached computations
@st.cache_data(show_spinner=False)
def _load_street_cached(folder: str, stamp: float) -> dict:  # noqa: ARG001 - stamp is part of the cache key
    return load_street(folder)


def _folder_stamp(folder: Path) -> float:
    return max((p.stat().st_mtime for p in folder.glob("*.*")), default=0.0)


@st.cache_data(show_spinner=False)
def _timeline_cached(readings: pd.DataFrame, homes_json: str) -> pd.DataFrame:
    return build_timeline(readings, {"homes": json.loads(homes_json)})


def timeline() -> pd.DataFrame:
    """The shared 5-minute timeline for the current street. Built once per change to the readings
    or the homes and kept in session state, so every step and the 3D views reuse the same frame."""
    s = street()
    if s is None:
        return build_timeline(empty_readings(), {})
    home_list = s["meta"].get("homes") or []
    homes_json = json.dumps(home_list, sort_keys=True, default=str)
    key = (rev(), st.session_state.get("data_rev", 0), homes_json)
    cached = st.session_state.get("tl_cache")
    if cached is not None and cached[0] == key:
        return cached[1]
    tl = _timeline_cached(only_included(s["readings"], home_list), homes_json)
    st.session_state.tl_cache = (key, tl)
    return tl


def alarms() -> pd.DataFrame:
    """Alarms of the homes whose data may be used."""
    s = street()
    if s is None:
        return empty_alarms()
    return only_included(s["alarms"], s["meta"].get("homes") or [])


@st.cache_data(show_spinner=False)
def cached_read_csv(file_bytes: bytes, home: str) -> tuple[pd.DataFrame, list[str]]:
    return read_csv(file_bytes, home)


@st.cache_data(show_spinner=False)
def cached_metrics(tl: pd.DataFrame, limit: float) -> dict:
    return analysis.timeline_metrics(tl, limit)


@st.cache_data(show_spinner=False)
def cached_windows(tl: pd.DataFrame) -> list[dict]:
    return analysis.switch_off_windows(tl)


@st.cache_data(show_spinner=False)
def cached_overview(tl: pd.DataFrame, homes_json: str, limit: float) -> dict:
    return analysis.street_overview(tl, {"homes": json.loads(homes_json)}, limit)


def overview() -> dict:
    homes_json = json.dumps(included_meta().get("homes") or [], sort_keys=True, default=str)
    return cached_overview(timeline(), homes_json, upper())


# ------------------------------------------------------------------ changing state
def clear_results() -> None:
    """Inputs changed: drop the investigation and the notes built from it."""
    st.session_state.result = None
    st.session_state.run_log = []
    st.session_state.notes = {}
    st.session_state.visited = st.session_state.visited - {"Investigate", "Reports"}


def set_street(new_street: dict) -> None:
    """Replace the whole street and everything that depended on the old one."""
    st.session_state.street = new_street
    st.session_state.street_rev = rev() + 1
    for key in ("files", "uploader_rev", "extractions", "dates", "notes"):
        st.session_state[key] = {}
    st.session_state.result = None
    st.session_state.run_log = []
    st.session_state.visited = set()
    st.session_state.step = "Street"


def load_demo() -> None:
    """Load the synthetic street, creating it first if the sample files are missing."""
    try:
        if not (config.SAMPLE_DIR / "street.json").exists():
            from feeder.sample import generate_street, render_demo_screenshots
            render_demo_screenshots(generate_street(config.SAMPLE_DIR), "H3")
        set_street(_load_street_cached(str(config.SAMPLE_DIR), _folder_stamp(config.SAMPLE_DIR)))
    except Exception as exc:  # noqa: BLE001 - shown as a friendly message
        remember_error("load demo street", exc)
        flash("error", "The demo street could not be loaded. Run `python scripts/make_sample_data.py` and try again.")


def real_streets() -> list[str]:
    if not config.REAL_DIR.exists():
        return []
    return sorted(p.name for p in config.REAL_DIR.iterdir() if (p / "street.json").exists())


def load_real(name: str) -> None:
    folder = config.REAL_DIR / name
    try:
        set_street(_load_street_cached(str(folder), _folder_stamp(folder)))
    except Exception as exc:  # noqa: BLE001
        remember_error("load real street", exc)
        flash("error", f"The street folder '{name}' could not be loaded. Check street.json and the CSV files.")


@safe_callback("start an empty street")
def new_empty_street() -> None:
    set_street({"meta": {"street_name": "New street", "synthetic": False, "date": None, "homes": []},
                "readings": empty_readings(), "alarms": empty_alarms()})


@safe_callback("reset")
def reset_all() -> None:
    """Back to the start screen. Keeps the voltage limit setting."""
    keep_upper = upper()
    for key in list(st.session_state.keys()):
        del st.session_state[key]
    init_state()
    st.session_state.upper = keep_upper


def _replace_meta(**changes) -> None:
    s = street()
    st.session_state.street = {**s, "meta": {**s["meta"], **changes}}


def update_homes(new_homes: list[dict]) -> bool:
    """Save edited homes. Returns True if anything changed (results are then cleared)."""
    if street() is None or new_homes == (meta().get("homes") or []):
        return False
    _replace_meta(homes=new_homes)
    clear_results()
    return True


def update_street_details(name: str, day: str | None) -> None:
    """Street label and date. Changing them does not change any finding, so results stay."""
    if street() is None or (name == meta().get("street_name") and day == meta().get("date")):
        return
    _replace_meta(street_name=name, date=day)


def set_consent(home: str, value: bool) -> None:
    new_homes = [{**h, "consent": value} if h.get("code") == home else h for h in meta().get("homes") or []]
    update_homes(new_homes)


def add_to_timeline(readings: pd.DataFrame, alarms: pd.DataFrame | None) -> None:
    """Merge reviewed readings and alarms (each row carries its home code) into the street."""
    s = street()
    new_readings = merge_readings(s["readings"], readings) if not readings.empty else s["readings"]
    new_alarms = s["alarms"]
    if alarms is not None and not alarms.empty:
        new_alarms = normalise_alarms(pd.concat([s["alarms"], alarms], ignore_index=True))
        new_alarms = new_alarms.drop_duplicates(subset=["home", "timestamp", "message"]).reset_index(drop=True)
    st.session_state.street = {**s, "readings": new_readings, "alarms": new_alarms}
    st.session_state.data_rev = st.session_state.get("data_rev", 0) + 1
    clear_results()


# ------------------------------------------------------------------ steps
def go(step: str) -> None:
    """Button callback: move to another step."""
    if step in STEPS:
        st.session_state.step = step


def mark_visited(step: str) -> None:
    st.session_state.visited = st.session_state.visited | {step}


def completed_steps() -> set[str]:
    """Steps that are done, used to tick them off in the stepper."""
    done: set[str] = set()
    if len(meta().get("homes") or []) >= config.MIN_HOMES_FOR_COMPARISON:
        done.add("Street")
    s = street()
    if s is not None and not s["readings"].empty:
        done.add("Upload")
        if "Timeline" in st.session_state.visited:
            done.add("Timeline")
    if st.session_state.get("result"):
        done.add("Investigate")
    if st.session_state.get("notes"):
        done.add("Reports")
    return done
