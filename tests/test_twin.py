"""The adapter between the app and street3d: our home and finding shapes, consent, the limit,
and the synthetic badge on the voltage landscape."""
from pathlib import Path

import street3d
from street3d import build_payload
from ui import twin

HOMES = [
    {"code": "H2", "position": 2, "capacity_kw": 4.0, "consent": True},
    {"code": "H1", "position": 1, "capacity_kw": 5.0, "consent": True},
    {"code": "H3", "position": 3, "capacity_kw": 5.0, "consent": False},
    {"code": "H4", "position": 4, "capacity_kw": None},  # consent not recorded: kept, as on the timeline
]


def test_twin_homes_use_codes_in_street_order_and_respect_consent():
    out = twin.twin_homes(HOMES)
    assert [h["home_id"] for h in out] == ["H1", "H2", "H4"]
    assert out[0] == {"home_id": "H1", "position": 1, "capacity_kw": 5.0}


def test_twin_findings_map_causes_and_skip_the_rest():
    findings = [
        {"home": "H3", "cause": "inverter_settings"},
        {"home": "H5", "cause": "street_voltage"},
        {"home": "H6", "cause": "street_voltage"},
        {"home": "H1", "cause": "no_trips"},
        {"home": "H2", "cause": "insufficient_evidence"},
    ]
    assert twin.twin_findings(findings) == [
        {"homes": ["H3"], "likely_cause": "settings_suspect"},
        {"homes": ["H5", "H6"], "likely_cause": "street_overvoltage"},
    ]
    assert twin.twin_findings(None) is None


def test_demo_payload_marks_the_settings_home_amber(demo_street, demo_result):
    p = build_payload(demo_street["tl"], twin.twin_homes(demo_street["meta"]["homes"]),
                      twin.twin_findings(demo_result["findings"]), synthetic=True)
    assert [h["id"] for h in p["homes"]] == ["H1", "H2", "H3", "H4", "H5", "H6"]
    causes = {h["id"]: h["cause"] for h in p["homes"]}
    assert causes["H3"] == "settings_suspect"
    assert causes["H5"] == causes["H6"] == "street_overvoltage"
    assert any(any(day["off"]["H6"]) for day in p["days"])


def test_landscape_carries_the_synthetic_badge_and_the_chosen_limit(demo_street):
    tl = demo_street["tl"]
    day = str(tl["timestamp"].dt.date.min())
    fig = twin.landscape(tl, twin.twin_homes(demo_street["meta"]["homes"]), day, 245.0, synthetic=True)
    assert any(a.text == "Synthetic demo data" for a in fig.layout.annotations)
    assert fig.data[1].z[0][0] == 245.0


def test_landscape_for_real_data_has_no_synthetic_badge(demo_street):
    tl = demo_street["tl"]
    day = str(tl["timestamp"].dt.date.min())
    fig = twin.landscape(tl, twin.twin_homes(demo_street["meta"]["homes"]), day, 243.8, synthetic=False)
    assert not any(a.text == "Synthetic demo data" for a in fig.layout.annotations)


def test_compact_landscape_keeps_the_phone_camera_and_height(demo_street):
    tl = demo_street["tl"]
    day = str(tl["timestamp"].dt.date.min())
    homes = twin.twin_homes(demo_street["meta"]["homes"])
    wide = twin.landscape(tl, homes, day, 243.8, synthetic=True)
    phone = twin.landscape(tl, homes, day, 243.8, synthetic=True, compact=True)
    assert phone.layout.height == 430
    assert phone.layout.scene.camera.eye.x != wide.layout.scene.camera.eye.x
    badge = next(a for a in phone.layout.annotations if a.text == "Synthetic demo data")
    assert (badge.x, badge.y) == (0, 0), "clear of the two-line compact title"


def test_landscape_is_none_when_the_day_has_no_voltage(demo_street):
    tl = demo_street["tl"].assign(voltage_v=float("nan"))  # e.g. CSV exports with power only
    day = str(tl["timestamp"].dt.date.min())
    assert twin.landscape(tl, twin.twin_homes(demo_street["meta"]["homes"]), day, 243.8, synthetic=True) is None


def test_landscape_is_none_when_no_listed_home_has_data_that_day(demo_street):
    tl = demo_street["tl"]
    day = str(tl["timestamp"].dt.date.min())
    homes = [{"home_id": "H9", "position": 1, "capacity_kw": 5.0}]
    assert twin.landscape(tl, homes, day, 243.8, synthetic=False) is None


def test_scene_tooltip_escapes_home_ids():
    html = (Path(street3d.__file__).parent / "scene.html").read_text(encoding="utf-8")
    assert "esc(id)" in html
    assert "'<b>' + id + '</b>'" not in html
