"""Tests for the 3D module.  TERMINAL:  python -m pytest -q tests/test_street3d.py"""

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from street3d import build_payload, scene_html, voltage_landscape_figure  # noqa: E402

HERE = Path(__file__).resolve().parent.parent / "street3d"


def _sample():
    tl = pd.read_csv(HERE / "sample_timeline_synthetic.csv", parse_dates=["timestamp"])
    street = json.loads((HERE / "sample_street_synthetic.json").read_text())
    return tl, street


def test_payload_shape_and_causes():
    tl, street = _sample()
    p = build_payload(tl, street["homes"], street["findings"], synthetic=True)
    assert [h["id"] for h in p["homes"]] == ["H1", "H2", "H3", "H4", "H5", "H6"]
    causes = {h["id"]: h["cause"] for h in p["homes"]}
    assert causes["H3"] == "settings_suspect" and causes["H6"] == "street_overvoltage"
    d = p["days"][0]
    assert len(d["times"]) == len(d["v"]["H1"]) == len(d["p"]["H1"]) == len(d["off"]["H1"])
    assert any(d["off"]["H6"])
    json.dumps(p)  # must be valid JSON (no NaN)


def test_missing_values_and_consent():
    tl, street = _sample()
    tl.loc[tl.index[:10], "voltage_v"] = float("nan")
    homes = [dict(h) for h in street["homes"]]
    homes[0]["consent"] = False
    p = build_payload(tl, homes)
    assert "H1" not in {h["id"] for h in p["homes"]}
    assert "NaN" not in json.dumps(p)


def test_column_aliases_and_dict_homes():
    tl, street = _sample()
    tl = tl.rename(columns={"voltage_v": "voltage", "power_kw": "power"})
    homes = {h["home_id"]: h for h in street["homes"]}
    p = build_payload(tl, homes)
    assert p["days"][0]["v"]["H6"][0] is not None


def test_scene_html_is_self_contained():
    tl, street = _sample()
    html = scene_html(build_payload(tl, street["homes"]))
    assert "/*__THREE__*/" not in html and "/*__PAYLOAD__*/" not in html
    assert "three.js" in html.lower() or "THREE" in html
    assert "cdn" not in html.lower()  # works offline


def test_landscape_has_surface_and_limit_plane():
    tl, street = _sample()
    fig = voltage_landscape_figure(tl, street["homes"], day="2026-10-12")
    assert len(fig.data) == 2 and fig.data[1].name == "Legal limit"


def test_compact_landscape_for_phones():
    tl, street = _sample()
    fig = voltage_landscape_figure(tl, street["homes"], day="2026-10-12", compact=True)
    assert fig.layout.height == 430


def test_scene_has_mobile_layout_and_touch_controls():
    tl, street = _sample()
    html = scene_html(build_payload(tl, street["homes"]))
    for marker in ['name="viewport"', "body.compact", "pointercancel", "id=\"zin\"", "touch-action: pan-y"]:
        assert marker in html
