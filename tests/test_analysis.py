"""Checks the detective finds the right causes on the synthetic street."""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from feeder import analysis  # noqa: E402
from feeder.sample import generate_street  # noqa: E402
from feeder.timeline import build_timeline, load_street  # noqa: E402


@pytest.fixture(scope="module")
def street(tmp_path_factory):
    folder = generate_street(tmp_path_factory.mktemp("street"))
    s = load_street(folder)
    s["tl"] = build_timeline(s["readings"], s["meta"])
    return s


@pytest.fixture(scope="module")
def result(street):
    return analysis.investigate(street["tl"], street["meta"], street["alarms"])


def causes(result):
    return {f["home"]: f["cause"] for f in result["findings"]}


def test_far_end_homes_are_street_voltage(result):
    c = causes(result)
    assert c["H5"] == "street_voltage"
    assert c["H6"] == "street_voltage"


def test_h3_is_inverter_settings(result):
    assert causes(result)["H3"] == "inverter_settings"


def test_other_homes_keep_running(result):
    c = causes(result)
    assert c["H1"] == c["H2"] == c["H4"] == "no_trips"


def test_energy_loss_is_estimated_and_positive(result):
    assert result["totals"]["kwh_lost"] > 0
    for t in result["trips"]:
        assert t["energy"]["kwh"] is None or t["energy"]["tag"] == "Estimated"


def test_never_says_confirmed_or_advises_changing_settings(result):
    text = str(result).lower()
    assert "confirmed" not in text
    assert "change the setting" not in text and "change your setting" not in text


def test_insufficient_evidence_with_too_few_homes(street):
    tl = street["tl"]
    only_two = tl[tl["home"].isin(["H5", "H1"])]
    meta = {**street["meta"], "homes": [h for h in street["meta"]["homes"] if h["code"] in ("H5", "H1")]}
    r = analysis.investigate(only_two, meta)
    assert {f["home"]: f["cause"] for f in r["findings"]}["H5"] == "insufficient_evidence"


def test_trip_detection_without_status_column(street):
    readings = street["readings"].copy()
    readings["status"] = pd.NA
    tl = build_timeline(readings, street["meta"])
    trips = analysis.trip_list(tl)
    assert any(t["home"] == "H6" for t in trips)
    assert not any(t["home"] == "H1" for t in trips)


def test_neighbour_snapshot_has_all_homes(street):
    first = analysis.trip_list(street["tl"])[0]
    snap = analysis.neighbour_snapshot(street["tl"], first["start"])
    assert len(snap["homes"]) == 6
