"""End-to-end walk through the 5 steps in offline mode with Streamlit's AppTest.
No Gemini calls: config.MOCK is forced on and the disk cache is bypassed."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from feeder import config, gemini

APP = str(Path(__file__).resolve().parent.parent / "app.py")
STEPS = ("Street", "Upload", "Timeline", "Investigate", "Reports")


@pytest.fixture()
def offline(monkeypatch):
    monkeypatch.setattr(config, "MOCK", True)
    monkeypatch.setattr(gemini, "cache_get", lambda kind, key: None)
    monkeypatch.setattr(gemini, "cache_put", lambda *a, **k: None)


def _text(at: AppTest) -> str:
    parts = [m.value for m in at.markdown] + [m.value for m in at.caption]
    parts += [e.value for e in at.info] + [e.value for e in at.error] + [e.value for e in at.success]
    return "\n".join(str(p) for p in parts)


def _ok(at: AppTest) -> None:
    assert not at.exception, at.exception
    assert at.session_state["last_error"] is None, at.session_state["last_error"]
    assert not at.error, [e.value for e in at.error]


def _goto(at: AppTest, step: str) -> AppTest:
    at.session_state["step"] = step
    return at.run()


@pytest.fixture()
def demo(offline):
    at = AppTest.from_file(APP, default_timeout=60).run()
    _ok(at)
    at.button(key="land_demo").click().run()
    _ok(at)
    return at


def test_start_screen_loads_without_errors(offline):
    at = AppTest.from_file(APP, default_timeout=60).run()
    _ok(at)
    assert "Offline mode" in _text(at)


def test_every_step_renders_with_synthetic_badge(demo):
    for step in STEPS:
        _goto(demo, step)
        _ok(demo)
        text = _text(demo)
        assert "Synthetic demo data" in text, step
        assert "—" not in text, f"em dash on {step}"


def test_full_offline_flow(demo):
    at = demo
    # Step 2: attach the demo screenshots for H3, read them, add one to the timeline
    _goto(at, "Upload")
    at.button(key="demo-H3").click().run()
    _ok(at)
    at.button(key="ai-read-all").click().run()
    _ok(at)
    recs = at.session_state["extractions"]["H3"]
    assert len(recs) == 2 and all(r["error"] is None for r in recs.values())
    name = sorted(recs)[0]
    at.button(key=f"add_{at.session_state['street_rev']}_H3_{name}").click().run()
    _ok(at)
    assert at.session_state["extractions"]["H3"][name]["added"]

    # Step 3 and 4: the investigation runs offline with the rule-based engine
    _goto(at, "Timeline")
    _ok(at)
    _goto(at, "Investigate")
    at.button(key="ai-run").click().run()
    _ok(at)
    res = at.session_state["result"]
    causes = {f["home"]: f["cause"] for f in res["findings"]}
    assert causes["H3"] == "inverter_settings"
    assert causes["H5"] == causes["H6"] == "street_voltage"
    assert at.session_state["run_log"], "status box log is kept"

    # Step 5: notes are only written on a button press, then kept in session state
    _goto(at, "Reports")
    assert at.session_state["notes"] == {}
    at.button(key="ai-notes-one").click().run()
    _ok(at)
    notes = at.session_state["notes"]
    assert {lang for _, lang in notes} == {"en", "si", "ta"}
    text = _text(at)
    assert "## Requested action" in text
    assert "change the setting" not in text.lower()


def test_timeline_shows_the_3d_twin_and_one_view_at_a_time(demo):
    at = demo
    _goto(at, "Timeline")
    _ok(at)
    assert len(at.get("iframe")) == 1, "the 3D street twin"
    assert len(at.get("plotly_chart")) == 1, "only the 3D voltage landscape"
    at.session_state["w_tl_view"] = "2D charts"
    at.run()
    _ok(at)
    assert len(at.get("iframe")) == 1
    assert len(at.get("plotly_chart")) == 2, "voltage and solar output charts"


def test_timeline_survives_a_day_without_voltage(demo):
    at = demo
    s = at.session_state["street"]
    at.session_state["street"] = {**s, "readings": s["readings"].assign(voltage_v=float("nan"))}
    at.session_state["data_rev"] = at.session_state["data_rev"] + 1  # as add_to_timeline does
    _goto(at, "Timeline")
    _ok(at)
    assert len(at.get("iframe")) == 1, "the 3D street still shows output and switch-offs"
    assert any("No voltage readings" in str(i.value) for i in at.info)


def test_investigate_shows_the_3d_twin_after_the_run(demo):
    at = demo
    _goto(at, "Investigate")
    _ok(at)
    assert len(at.get("iframe")) == 0, "2D diagram before the run"
    at.button(key="ai-run").click().run()
    _ok(at)
    assert len(at.get("iframe")) == 1


def test_timeline_is_built_once_and_reused_across_steps(demo):
    at = demo
    _goto(at, "Timeline")
    first = at.session_state["tl_cache"][1]
    _goto(at, "Investigate")
    at.button(key="ai-run").click().run()
    _goto(at, "Reports")
    assert at.session_state["tl_cache"][1] is first


def test_withdrawn_consent_leaves_the_home_out_of_the_investigation(demo):
    at = demo
    _goto(at, "Upload")
    at.checkbox(key=f"w_consent_{at.session_state['street_rev']}_H3").uncheck().run()
    _ok(at)
    _goto(at, "Investigate")
    at.button(key="ai-run").click().run()
    _ok(at)
    res = at.session_state["result"]
    assert all(t["home"] != "H3" for t in res["trips"])
    assert {f["home"]: f["cause"] for f in res["findings"]}.get("H3") != "inverter_settings"
    for step in ("Street", "Timeline", "Reports"):
        _goto(at, step)
        _ok(at)


def test_visiting_the_street_step_keeps_homes_and_results(demo):
    at = demo
    before = [dict(h) for h in at.session_state["street"]["meta"]["homes"]]
    _goto(at, "Investigate")
    at.button(key="ai-run").click().run()
    _goto(at, "Street")
    _ok(at)
    assert at.session_state["street"]["meta"]["homes"] == before
    assert at.session_state["result"] is not None, "an unchanged editor must not clear the investigation"


def test_changing_the_limit_clears_old_results(demo):
    at = demo
    _goto(at, "Investigate")
    at.button(key="ai-run").click().run()
    assert at.session_state["result"] is not None
    at.number_input(key="upper").set_value(245.0).run()
    _ok(at)
    assert at.session_state["result"] is None


def test_reset_returns_to_start(demo):
    demo.button(key="sb_reset").click().run()
    _ok(demo)
    assert demo.session_state["street"] is None
