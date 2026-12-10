"""The detective's tools. Plain, testable rules - no AI here.

The ADK agent (agent.py) calls these as tools, and the rule-based engine (`investigate`)
runs the same steps without AI so we can cross-check the agent.

Language rule: causes are always "likely", never "confirmed". The distributor confirms on site.
The app never recommends changing inverter settings.
"""
from __future__ import annotations

from datetime import timedelta

import pandas as pd

from . import config

CAUSES = {
    "street_voltage": {
        "label": "Likely street voltage problem",
        "who_fixes": "Electricity distributor",
    },
    "inverter_settings": {
        "label": "Likely inverter settings too strict",
        "who_fixes": "Registered installer, only with the distributor's written permission",
    },
    "insufficient_evidence": {
        "label": "Not enough evidence yet",
        "who_fixes": "Collect more data (more homes or more days)",
    },
    "no_trips": {
        "label": "No switch-offs found",
        "who_fixes": "Nothing to do",
    },
}


def _ts(x) -> str:
    return pd.Timestamp(x).strftime("%Y-%m-%d %H:%M")


def _num(x):
    return None if x is None or pd.isna(x) else round(float(x), 2)


def by_position(homes: list[dict]) -> list[dict]:
    """Homes ordered from the transformer; homes without a position yet go last."""
    return sorted(homes, key=lambda h: (h.get("position") is None, h.get("position") or 0))


# ---------------------------------------------------------------- tool 1
def voltage_limits(upper: float | None = None) -> dict:
    return {
        "nominal_v": config.NOMINAL_V,
        "upper_limit_v": upper or config.UPPER_LIMIT_V,
        "lower_limit_v": config.LOWER_LIMIT_V,
        "source": config.LIMIT_SOURCE,
    }


# ---------------------------------------------------------------- tool 2
def street_overview(tl: pd.DataFrame, meta: dict, upper: float | None = None) -> dict:
    upper = upper or config.UPPER_LIMIT_V
    homes = []
    for h in by_position(meta.get("homes", [])):
        g = tl[tl["home"] == h["code"]]
        trips = _trip_runs(g)
        homes.append({
            "home": h["code"],
            "position_from_transformer": h.get("position"),
            "capacity_kw": h.get("capacity_kw"),
            "data_points": int(g["voltage_v"].notna().sum()),
            "max_voltage_v": _num(g["voltage_v"].max()),
            "minutes_above_limit": int((g["voltage_v"] > upper).sum() * config.INTERVAL_MIN),
            "trip_count": len(trips),
        })
    return {
        "street": meta.get("street_name"),
        "synthetic": bool(meta.get("synthetic")),
        "date": meta.get("date"),
        "interval_min": config.INTERVAL_MIN,
        "upper_limit_v": upper,
        "time_note": config.TIMEZONE_NOTE,
        "homes": homes,
    }


# ---------------------------------------------------------------- tool 3
def _trip_runs(g: pd.DataFrame) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """Contiguous runs of tripped=True for one home -> [(start, end_exclusive)]."""
    g = g.sort_values("timestamp")
    runs, start, last = [], None, None
    for ts, tr in zip(g["timestamp"], g["tripped"].fillna(False)):
        if tr and start is None:
            start = ts
        if not tr and start is not None:
            runs.append((start, ts))
            start = None
        last = ts
    if start is not None:
        runs.append((start, last + timedelta(minutes=config.INTERVAL_MIN)))
    return runs


def switch_off_windows(tl: pd.DataFrame) -> list[dict]:
    """Time windows when at least one home was switched off, overlapping runs merged.
    Returns [{"start", "end", "homes"}] sorted by start, for shading charts."""
    runs = sorted((start, end, home) for home, g in tl.groupby("home") for start, end in _trip_runs(g))
    windows: list[dict] = []
    for start, end, home in runs:
        if windows and start <= windows[-1]["end"]:
            last = windows[-1]
            windows[-1] = {"start": last["start"], "end": max(last["end"], end),
                           "homes": sorted({*last["homes"], home})}
        else:
            windows.append({"start": start, "end": end, "homes": [home]})
    return windows


def timeline_metrics(tl: pd.DataFrame, upper: float | None = None) -> dict:
    """Headline numbers for the timeline page: homes with data, switch-offs, total minutes
    above the upper limit (summed over homes) and the highest voltage seen."""
    upper = upper or config.UPPER_LIMIT_V
    volts = tl["voltage_v"].dropna() if "voltage_v" in tl else pd.Series(dtype=float)
    if tl.empty or volts.empty:
        return {"homes": int(tl["home"].nunique()) if not tl.empty else 0, "switch_offs": 0,
                "minutes_above_limit": 0, "peak_voltage_v": None, "peak_home": None}
    peak_idx = volts.idxmax()
    return {
        "homes": int(tl["home"].nunique()),
        "switch_offs": sum(len(_trip_runs(g)) for _, g in tl.groupby("home")),
        "minutes_above_limit": int((volts > upper).sum() * config.INTERVAL_MIN),
        "peak_voltage_v": _num(volts.max()),
        "peak_home": tl.loc[peak_idx, "home"],
    }


def trip_list(tl: pd.DataFrame, alarms: pd.DataFrame | None = None) -> list[dict]:
    trips = []
    for home, g in tl.groupby("home"):
        for i, (start, end) in enumerate(_trip_runs(g), 1):
            v = _voltage_at_trip(g, start)
            trips.append({
                "trip_id": f"{home}-{i}",
                "home": home,
                "start": _ts(start),
                "end": _ts(end),
                "duration_min": int((end - start).total_seconds() // 60),
                "voltage_at_trip_v": _num(v),
                "alarm": _nearest_alarm(alarms, home, start),
            })
    return sorted(trips, key=lambda t: (t["start"], t["home"]))


def _voltage_at_trip(g: pd.DataFrame, start) -> float | None:
    """Voltage at the trip moment; fall back to the last reading just before it."""
    row = g[g["timestamp"] == start]
    if not row.empty and pd.notna(row["voltage_v"].iloc[0]):
        return float(row["voltage_v"].iloc[0])
    before = g[(g["timestamp"] < start) & g["voltage_v"].notna()].sort_values("timestamp")
    if not before.empty and (start - before["timestamp"].iloc[-1]) <= timedelta(minutes=10):
        return float(before["voltage_v"].iloc[-1])
    return None


def _nearest_alarm(alarms, home, start) -> str | None:
    if alarms is None or alarms.empty:
        return None
    a = alarms[alarms["home"] == home]
    if a.empty:
        return None
    diff = (a["timestamp"] - start).abs()
    i = diff.idxmin()
    if diff[i] <= timedelta(minutes=config.SIMULTANEITY_MIN):
        code = a.loc[i, "code"]
        return f"{a.loc[i, 'message']}" + (f" ({code})" if pd.notna(code) and code else "")
    return None


# ---------------------------------------------------------------- tool 4
def neighbour_snapshot(tl: pd.DataFrame, timestamp: str) -> dict:
    ts = pd.Timestamp(timestamp).floor(f"{config.INTERVAL_MIN}min")
    rows = tl[tl["timestamp"] == ts]
    homes = [{
        "home": r.home,
        "voltage_v": _num(r.voltage_v),
        "power_kw": _num(r.power_kw),
        "state": "switched off" if r.tripped else ("running" if pd.notna(r.voltage_v) else "no data"),
    } for r in rows.itertuples()]
    return {"timestamp": _ts(ts), "homes": homes}


# ---------------------------------------------------------------- tool 5
def classify_trip(tl: pd.DataFrame, trip: dict, upper: float | None = None) -> dict:
    upper = upper or config.UPPER_LIMIT_V
    home, v = trip["home"], trip["voltage_at_trip_v"]
    snap = neighbour_snapshot(tl, trip["start"])["homes"]
    others = [n for n in snap if n["home"] != home and n["voltage_v"] is not None]
    observed, estimated = [], []

    if v is None or len(others) + 1 < config.MIN_HOMES_FOR_COMPARISON:
        cause = "insufficient_evidence"
        observed.append(
            f"{home} switched off at {trip['start'][11:]}, but there is "
            + ("no voltage reading at that moment." if v is None
               else f"data from only {len(others) + 1} home(s) at that moment.")
        )
    elif v >= upper:
        cause = "street_voltage"
        above = [n["home"] for n in others if n["voltage_v"] >= upper]
        t0 = pd.Timestamp(trip["start"])
        win = timedelta(minutes=config.SIMULTANEITY_MIN)
        together = sorted({h for h, g in tl.groupby("home") if h != home and any(
            abs(s - t0) <= win for s, _ in _trip_runs(g))})
        observed.append(f"{home} voltage was {v} V at {trip['start'][11:]}, above the {upper} V reference.")
        if above:
            observed.append(f"Neighbours also above {upper} V at the same moment: {', '.join(above)}.")
        if together:
            observed.append(f"Neighbours that also switched off within {config.SIMULTANEITY_MIN} min: {', '.join(together)}.")
        estimated.append("The street's voltage is likely too high at this point of the line.")
    else:
        higher_running = [n for n in others if n["voltage_v"] > v and n["state"] == "running"]
        if higher_running:
            cause = "inverter_settings"
            best = max(higher_running, key=lambda n: n["voltage_v"])
            observed.append(f"{home} switched off at {v} V, below the {upper} V reference.")
            observed.append(
                f"At the same moment {best['home']} was running at a higher {best['voltage_v']} V"
                + (f" (also running higher: {', '.join(n['home'] for n in higher_running if n is not best)})."
                   if len(higher_running) > 1 else ".")
            )
            estimated.append(f"{home}'s overvoltage protection is likely set stricter than its neighbours'.")
        else:
            cause = "insufficient_evidence"
            observed.append(f"{home} switched off at {v} V (below {upper} V) and no neighbour at a higher "
                            "voltage was running to compare with.")
    return {
        "trip_id": trip["trip_id"],
        "home": home,
        "cause": cause,
        "label": CAUSES[cause]["label"],
        "observed": observed,
        "estimated": estimated,
    }


# ---------------------------------------------------------------- tool 6
def estimate_energy_loss(tl: pd.DataFrame, trip: dict, meta: dict) -> dict:
    """Energy not produced while switched off, estimated from neighbours that kept running
    (their kW per kW of panels x this home's size). Returns kwh=None if it can't be estimated."""
    caps = {h["code"]: h.get("capacity_kw") for h in meta.get("homes", [])}
    cap = caps.get(trip["home"])
    if not cap:
        return {"trip_id": trip["trip_id"], "kwh": None, "note": "System size unknown; not enough information."}
    start, end = pd.Timestamp(trip["start"]), pd.Timestamp(trip["end"])
    window = tl[(tl["timestamp"] >= start) & (tl["timestamp"] < end)]
    kwh, missing = 0.0, 0
    for ts, g in window.groupby("timestamp"):
        run = g[(~g["tripped"]) & (g["home"] != trip["home"]) & g["power_kw"].notna()]
        ratios = [r.power_kw / caps[r.home] for r in run.itertuples() if caps.get(r.home)]
        if not ratios:
            missing += 1
            continue
        kwh += float(pd.Series(ratios).median()) * cap * config.INTERVAL_MIN / 60
    if missing and kwh == 0:
        return {"trip_id": trip["trip_id"], "kwh": None, "note": "No running neighbours to compare; not enough information."}
    return {
        "trip_id": trip["trip_id"],
        "kwh": round(kwh, 2),
        "tag": "Estimated",
        "note": "Estimated from the output of neighbours that kept running, scaled by system size."
        + (f" {missing} interval(s) had no comparison data." if missing else ""),
    }


# ---------------------------------------------------------------- rule-based engine
def investigate(tl: pd.DataFrame, meta: dict, alarms: pd.DataFrame | None = None,
                upper: float | None = None) -> dict:
    """Full investigation without AI. Returns the same shape the agent returns."""
    upper = upper or config.UPPER_LIMIT_V
    trips = trip_list(tl, alarms)
    classified = []
    for t in trips:
        c = classify_trip(tl, t, upper)
        c["energy"] = estimate_energy_loss(tl, t, meta)
        classified.append({**t, **c})

    findings = []
    for h in by_position(meta.get("homes", [])):
        code = h["code"]
        mine = [c for c in classified if c["home"] == code]
        causes = {c["cause"] for c in mine}
        cause = ("no_trips" if not mine else
                 "street_voltage" if "street_voltage" in causes else
                 "inverter_settings" if "inverter_settings" in causes else
                 "insufficient_evidence")
        kwh = sum(c["energy"]["kwh"] or 0 for c in mine)
        key = next((c for c in mine if c["cause"] == cause), None)
        observed = list(key["observed"]) if key else []
        if len(mine) > 1:
            observed.insert(0, f"{code} switched off {len(mine)} times, {sum(c['duration_min'] for c in mine)} min in total.")
        estimated = list(key["estimated"]) if key else []
        if kwh:
            estimated.append(f"About {kwh:.1f} kWh of solar energy was not produced while switched off.")
        findings.append({
            "home": code,
            "cause": cause,
            "label": CAUSES[cause]["label"],
            "who_fixes": CAUSES[cause]["who_fixes"],
            "trip_count": len(mine),
            "kwh_lost": round(kwh, 2) if mine else 0.0,
            "observed": observed,
            "estimated": estimated,
        })

    n_street = sum(f["cause"] == "street_voltage" for f in findings)
    n_settings = sum(f["cause"] == "inverter_settings" for f in findings)
    total_kwh = round(sum(f["kwh_lost"] for f in findings), 2)
    summary = (f"{n_street} {'home' if n_street == 1 else 'homes'} likely affected by high street voltage, "
               f"{n_settings} {'inverter' if n_settings == 1 else 'inverters'} likely set too strictly. "
               f"About {total_kwh:.1f} kWh of solar energy estimated lost while switched off.")
    return {
        "engine": "rule-based",
        "summary": summary,
        "findings": findings,
        "trips": classified,
        "limits": voltage_limits(upper),
        "totals": {"street_voltage": n_street, "inverter_settings": n_settings, "kwh_lost": total_kwh},
    }
