"""Synthetic demo street (clearly labelled synthetic).

Six homes along one low-voltage line, H1 nearest the transformer, H6 at the far end.
Physics, simplified: street voltage at a home rises with the total solar power being
exported, and rises more the further the home is from the transformer.

Built-in story (what the detective should find):
  * H5 and H6 (far end) go above the 243.8 V reference and trip together -> street voltage problem.
  * H3 trips at ~240 V while H4 next door runs at a higher voltage -> H3's settings likely too strict.
  * H1, H2, H4 keep running.
"""
from __future__ import annotations

import json
import math
import random
from pathlib import Path

import pandas as pd

DATE = "2026-10-12"
DEMO_APP_NAME = "Demo inverter app (synthetic)"  # made up: no real brand on demo screenshots

# code, position from transformer, PV size kW, voltage rise at full export (V), trip setting (V)
HOMES = [
    ("H1", 1, 5.0, 3.0, 253.0),
    ("H2", 2, 4.0, 5.0, 253.0),
    ("H3", 3, 5.0, 10.5, 239.5),  # too strict (hidden truth, not written to output)
    ("H4", 4, 5.0, 11.5, 253.0),
    ("H5", 5, 6.0, 17.8, 247.0),
    ("H6", 6, 6.0, 18.5, 247.0),
]
BASE_V = 231.0
NETWORK_SHARE = 0.6
MIN_OFF_INTERVALS = 3  # stays off at least 15 min after a trip
RECONNECT_MARGIN_V = 1.0


def _solar_shape(minutes_from_midnight: float) -> float:
    """0 at 06:00 and 18:00, 1 near 12:10."""
    t = (minutes_from_midnight - 6 * 60) / (12 * 60)
    if t <= 0 or t >= 1:
        return 0.0
    return math.sin(math.pi * t) ** 3


def generate_street(out_dir: Path | str, seed: int = 7) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)

    times = pd.date_range(f"{DATE} 06:00", f"{DATE} 18:00", freq="5min")
    total_cap = sum(h[2] for h in HOMES)
    running = {h[0]: True for h in HOMES}
    off_count = {h[0]: 0 for h in HOMES}
    rows = {h[0]: [] for h in HOMES}
    alarms = {h[0]: [] for h in HOMES}

    for ts in times:
        mins = ts.hour * 60 + ts.minute
        shape = _solar_shape(mins) * (1 + rng.uniform(-0.03, 0.03))
        street_export = sum(cap * shape for code, _, cap, _, _ in HOMES if running[code]) / total_cap
        # Part of the rise comes from the wider network (other streets on the same transformer),
        # so one home switching off only lowers the voltage a little.
        export = NETWORK_SHARE * shape + (1 - NETWORK_SHARE) * street_export

        for code, _, cap, rise, setting in HOMES:
            v = round(BASE_V + rise * export + rng.uniform(-0.3, 0.3), 1)
            if running[code]:
                if v > setting:
                    running[code] = False
                    off_count[code] = 0
                    alarms[code].append((ts, "Grid overvoltage", "F01"))
            else:
                off_count[code] += 1
                if off_count[code] >= MIN_OFF_INTERVALS and v < setting - RECONNECT_MARGIN_V:
                    running[code] = True
                    alarms[code].append((ts, "Grid reconnected", "I05"))
            power = round(cap * shape * 0.93, 2) if running[code] else 0.0
            status = "running" if running[code] else "tripped"
            if shape == 0:
                status = "standby"
            rows[code].append((ts, v, power, status))

    for code, *_ in HOMES:
        df = pd.DataFrame(rows[code], columns=["timestamp", "voltage_v", "power_kw", "status"])
        df["timestamp"] = df["timestamp"].dt.strftime("%Y-%m-%d %H:%M")
        df.to_csv(out / f"{code}.csv", index=False)
        al = pd.DataFrame(alarms[code], columns=["timestamp", "message", "code"])
        if not al.empty:
            al["timestamp"] = pd.to_datetime(al["timestamp"]).dt.strftime("%Y-%m-%d %H:%M")
        al.to_csv(out / f"{code}_alarms.csv", index=False)

    meta = {
        "street_name": "Demo Street (synthetic)",
        "synthetic": True,
        "date": DATE,
        "note": "Synthetic data generated to match the overvoltage patterns PUCSL describes. Not real homes.",
        "homes": [
            {"code": code, "position": pos, "capacity_kw": cap, "consent": True}
            for code, pos, cap, _, _ in HOMES
        ],
    }
    (out / "street.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return out


def render_demo_screenshots(street_dir: Path | str, home: str = "H3") -> list[Path]:
    """Draw a fake 'inverter app' power curve and alarm list for one home (for the Upload demo)."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    street_dir = Path(street_dir)
    shots = street_dir / "screenshots"
    shots.mkdir(exist_ok=True)
    df = pd.read_csv(street_dir / f"{home}.csv", parse_dates=["timestamp"])
    al = pd.read_csv(street_dir / f"{home}_alarms.csv")

    fig, ax = plt.subplots(figsize=(6, 4), dpi=130)
    fig.patch.set_facecolor("#0f1b2d")
    ax.set_facecolor("#0f1b2d")
    ax.fill_between(df["timestamp"], df["power_kw"], color="#34c38f", alpha=0.35)
    ax.plot(df["timestamp"], df["power_kw"], color="#34c38f", lw=2)
    ax.set_title(f"{DEMO_APP_NAME}  |  Daily Power  |  {DATE}", color="white", fontsize=11)
    ax.set_ylabel("Power (kW)", color="white")
    ax.tick_params(colors="white")
    ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%H:%M"))
    for s in ax.spines.values():
        s.set_color("#44546a")
    ax.grid(color="#2a3a52")
    ax.text(0.01, 0.95, "SYNTHETIC DEMO", transform=ax.transAxes, color="#ffb020", fontsize=8)
    curve = shots / f"{home}_{DATE}_curve.png"
    fig.tight_layout()
    fig.savefig(curve)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(6, 4), dpi=130)
    fig.patch.set_facecolor("white")
    ax.axis("off")
    ax.text(0.02, 0.95, f"{DEMO_APP_NAME}  |  Alarm list  |  {DATE}", fontsize=10, weight="bold", va="top")
    ax.text(0.02, 0.86, "SYNTHETIC DEMO", fontsize=8, color="#b06000", va="top")
    y = 0.76
    for _, r in al.iterrows():
        ax.text(0.02, y, r["timestamp"][11:], fontsize=11, va="top", family="monospace")
        ax.text(0.22, y, f"[{r['code']}] {r['message']}", fontsize=11, va="top",
                color="#c0392b" if "overvoltage" in r["message"].lower() else "#2c3e50")
        y -= 0.08
        if y < 0.05:
            break
    alarms = shots / f"{home}_{DATE}_alarms.png"
    fig.savefig(alarms)
    plt.close(fig)
    return [curve, alarms]
