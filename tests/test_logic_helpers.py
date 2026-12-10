"""Tests for the bug fixes and the small logic helpers the redesigned UI relies on."""
import pandas as pd

from feeder import analysis, config
from feeder.reader import MOCK_SCREENSHOT, extraction_summary, screenshot_to_frames
from feeder.reports import distributor_report, findings_table
from feeder.timeline import build_timeline, merge_readings


# ------------------------------------------------------------------ analysis
def test_home_without_position_does_not_crash(demo_street):
    # Arrange: a home added in the editor before its position is filled in
    extra = {"code": "H7", "position": None, "capacity_kw": None, "consent": True}
    meta = {**demo_street["meta"], "homes": demo_street["meta"]["homes"] + [extra]}

    # Act
    overview = analysis.street_overview(demo_street["tl"], meta)
    result = analysis.investigate(demo_street["tl"], meta, demo_street["alarms"])

    # Assert: unknown positions are listed last
    assert overview["homes"][-1]["home"] == "H7"
    assert result["findings"][-1]["home"] == "H7"


def test_timeline_metrics_counts_trips_and_peak(demo_street):
    m = analysis.timeline_metrics(demo_street["tl"], config.UPPER_LIMIT_V)

    assert m["homes"] == 6
    assert m["switch_offs"] == len(analysis.trip_list(demo_street["tl"]))
    assert m["minutes_above_limit"] > 0
    assert m["peak_voltage_v"] >= config.UPPER_LIMIT_V
    assert m["peak_home"] in {"H5", "H6"}


def test_timeline_metrics_on_empty_timeline():
    m = analysis.timeline_metrics(pd.DataFrame(columns=["home", "timestamp", "voltage_v", "tripped"]), 243.8)
    assert m == {"homes": 0, "switch_offs": 0, "minutes_above_limit": 0,
                 "peak_voltage_v": None, "peak_home": None}


def test_switch_off_windows_merge_overlapping_homes(demo_street):
    windows = analysis.switch_off_windows(demo_street["tl"])

    assert windows, "the demo street has switch-offs"
    for w in windows:
        assert w["start"] < w["end"]
    # Windows never overlap after merging
    for a, b in zip(windows, windows[1:]):
        assert a["end"] <= b["start"]
    # H5 and H6 trip together on the demo street, so one window holds both
    assert any({"H5", "H6"} <= set(w["homes"]) for w in windows)


# ------------------------------------------------------------------ timeline
def test_merge_keeps_existing_values_when_new_ones_are_missing(demo_street):
    # Arrange: a power-only screenshot for a home that already has CSV data
    rd, _ = screenshot_to_frames(MOCK_SCREENSHOT, "H3", "2026-10-12")

    # Act
    merged = merge_readings(demo_street["readings"], rd.drop(columns="estimated"))

    # Assert: power is updated, voltage and status from the CSV survive
    row = merged[(merged["home"] == "H3") & (merged["timestamp"] == pd.Timestamp("2026-10-12 12:00"))].iloc[0]
    assert row["power_kw"] == 0.0
    assert pd.notna(row["voltage_v"])
    assert pd.notna(row["status"])
    assert len(merged) == len(demo_street["readings"])


def test_merge_adds_new_home_and_new_times(demo_street):
    new = pd.DataFrame({"home": ["H9", "H9"], "timestamp": ["2026-10-12 12:00", "2026-10-12 12:05"],
                        "voltage_v": [240.0, 241.0], "power_kw": [3.0, 3.1], "status": ["running", "running"]})
    merged = merge_readings(demo_street["readings"], new)
    assert (merged["home"] == "H9").sum() == 2
    assert len(merged) == len(demo_street["readings"]) + 2


def test_merge_findings_unchanged_after_power_only_screenshot(demo_street, demo_result):
    rd, _ = screenshot_to_frames(MOCK_SCREENSHOT, "H3", "2026-10-12")
    merged = merge_readings(demo_street["readings"], rd.drop(columns="estimated"))
    after = analysis.investigate(build_timeline(merged, demo_street["meta"]), demo_street["meta"],
                                 demo_street["alarms"])
    assert {f["home"]: f["cause"] for f in after["findings"]} == \
        {f["home"]: f["cause"] for f in demo_result["findings"]}


# ------------------------------------------------------------------ reader
def test_extraction_summary_for_chart_screenshot():
    s = extraction_summary(MOCK_SCREENSHOT)
    assert s["readings"] == len(MOCK_SCREENSHOT["readings"])
    assert s["alarms"] == 1
    assert s["method"] == "read from chart (estimated)"
    assert s["confidence"] == "medium"


def test_extraction_summary_for_printed_values_and_unclear_notes():
    printed = {"readings": [{"time": "12:00", "power_kw": 1.0, "voltage_v": 240.0, "estimated": False}],
               "alarms": [], "notes": None}
    assert extraction_summary(printed)["method"] == "read from text"
    assert extraction_summary(printed)["confidence"] == "high"

    unclear = {**printed, "notes": "Part of the table is cropped."}
    assert extraction_summary(unclear)["confidence"] == "medium"

    empty = {"readings": [], "alarms": [], "notes": None}
    assert extraction_summary(empty)["confidence"] == "low"


# ------------------------------------------------------------------ reports
def test_findings_table_has_one_row_per_home(demo_result):
    df = findings_table(demo_result)
    assert list(df["home"]) == [f["home"] for f in demo_result["findings"]]
    assert {"home", "cause", "label", "trip_count", "kwh_lost", "observed", "estimated"} <= set(df.columns)


def test_distributor_report_sections_and_safety(demo_result, demo_street):
    report = distributor_report(demo_result, demo_street["meta"])

    for heading in ("**Subject:**", "## Summary", "## Observed evidence", "## Estimated conclusions",
                    "## Requested action", "## Consent and limitations"):
        assert heading in report
    assert "SYNTHETIC DEMO DATA" in report
    assert "H5" in report and "H6" in report
    lower = report.lower()
    assert "confirmed" not in lower.replace("must be confirmed", "")
    assert "change the setting" not in lower and "change your setting" not in lower
    assert "—" not in report, "no em dashes"
