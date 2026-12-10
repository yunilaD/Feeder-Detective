"""The phone and desktop layouts in offline mode, with Streamlit's AppTest.
?view=phone forces the phone layout, as a phone's User-Agent does in a real browser."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app.py")
STEPS = ("Street", "Upload", "Timeline", "Investigate", "Reports")
DEMO_LABEL = "Try the demo street (synthetic data)"


def _app(view: str | None = None) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=60)
    if view:
        at.query_params["view"] = view
    return at.run()


def _ok(at: AppTest) -> None:
    assert not at.exception, at.exception
    assert at.session_state["last_error"] is None, at.session_state["last_error"]
    assert not at.error, [e.value for e in at.error]


def _goto(at: AppTest, step: str) -> AppTest:
    at.session_state["step"] = step
    return at.run()


def _loaded(view: str | None) -> AppTest:
    at = _app(view)
    _ok(at)
    at.button(key="land_demo").click().run()
    _ok(at)
    return at


@pytest.fixture()
def desktop(offline):
    return _loaded(None)


@pytest.fixture()
def phone(offline):
    return _loaded("phone")


# ------------------------------------------------------------------ page setup
def test_nothing_is_left_in_the_sidebar(offline):
    at = _app()
    assert len(at.sidebar.children) == 0
    at.button(key="land_demo").click().run()
    assert len(at.sidebar.children) == 0


def test_start_screen_offers_the_demo_street(offline):
    at = _app("phone")
    _ok(at)
    assert at.button(key="land_demo").label == DEMO_LABEL


def test_step_one_starts_with_the_demo_button_and_reset(desktop):
    assert desktop.button(key="top_demo").label == DEMO_LABEL
    desktop.button(key="top_reset").click().run()
    _ok(desktop)
    assert desktop.session_state["street"] is None


@pytest.mark.parametrize("step", STEPS)
def test_settings_are_on_every_step(desktop, step):
    _goto(desktop, step)
    _ok(desktop)
    assert desktop.number_input(key="upper").value == desktop.session_state["upper"]


# ------------------------------------------------------------------ phone stylesheet
def test_phone_stylesheet_has_the_touch_rules():
    from ui import styles

    css = styles._CSS
    phone = css[css.index("@media (max-width: 640px)"):]
    for rule in ("padding: 0.6rem 12px", "min-height: 44px", "font-size: 16px !important",
                 "repeat(2, minmax(0, 1fr))", "[class*=\"st-key-card\"] { padding: 12px"):
        assert rule in phone, rule
    assert styles.NOTE_FONTS.startswith("'Noto Sans Sinhala', 'Noto Sans Tamil'")


# ------------------------------------------------------------------ navigation
@pytest.mark.parametrize("view", [None, "phone"])
def test_every_step_ends_with_back_and_next(offline, view):
    at = _loaded(view)
    for i, step in enumerate(STEPS):
        _goto(at, step)
        _ok(at)
        keys = {b.key for b in at.button}
        assert (f"back_{step}" in keys) == (i > 0), step
        assert (f"next_{step}" in keys) == (i < len(STEPS) - 1), step


def test_back_and_next_move_between_steps(phone):
    phone.button(key="next_Street").click().run()
    assert phone.session_state["step"] == "Upload"
    phone.button(key="next_Upload").click().run()
    assert phone.session_state["step"] == "Timeline"
    phone.button(key="back_Timeline").click().run()
    assert phone.session_state["step"] == "Upload"


def test_phone_step_header_names_the_step(phone):
    _goto(phone, "Upload")
    header = [m.value for m in phone.markdown if "fd-phone-steps" in str(m.value)]
    assert header and "Step 2 of 5 · Upload" in header[0]
    assert 'style="width:40%"' in header[0]


def test_next_waits_for_data_on_the_upload_step(offline):
    at = _app()
    at.button(key="land_empty").click().run()
    _goto(at, "Upload")
    _ok(at)
    assert at.button(key="next_Upload").disabled


# ------------------------------------------------------------------ phone detection
@pytest.mark.parametrize("agent, expected", [
    ("Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) "
     "Chrome/126.0.0.0 Mobile Safari/537.36", True),
    ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) "
     "Version/17.5 Mobile/15E148 Safari/604.1", True),
    ("Mozilla/5.0 (iPad; CPU OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) "
     "Version/17.5 Mobile/15E148 Safari/604.1", False),
    ("Mozilla/5.0 (Linux; Android 14; SM-X710) AppleWebKit/537.36 (KHTML, like Gecko) "
     "Chrome/126.0.0.0 Safari/537.36", False),
    ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
     "Chrome/126.0.0.0 Safari/537.36", False),
    ("", False),
    (None, False),
])
def test_phone_agent(agent, expected):
    from ui.device import phone_agent

    assert phone_agent(agent) is expected


# ------------------------------------------------------------------ step 1: homes
def _homes(at: AppTest) -> dict[str, dict]:
    return {h["code"]: h for h in at.session_state["street"]["meta"]["homes"]}


def test_desktop_street_step_keeps_the_table_editor(desktop):
    rev = desktop.session_state["street_rev"]
    assert f"w_homes_{rev}" in desktop.session_state
    assert f"w_hpos_{rev}_H1" not in desktop.session_state


def test_phone_street_step_shows_home_cards(phone):
    rev = phone.session_state["street_rev"]
    assert f"w_homes_{rev}" not in phone.session_state, "no table editor on phones"
    assert phone.number_input(key=f"w_hpos_{rev}_H1").value == 1
    assert phone.number_input(key=f"w_hkw_{rev}_H2").value == _homes(phone)["H2"]["capacity_kw"]
    assert phone.toggle(key=f"w_hcon_{rev}_H3").value is True


def test_phone_home_cards_edit_add_and_remove(phone):
    rev = phone.session_state["street_rev"]
    phone.number_input(key=f"w_hkw_{rev}_H2").set_value(7.5).run()
    _ok(phone)
    assert _homes(phone)["H2"]["capacity_kw"] == 7.5

    phone.button(key="add_home").click().run()
    _ok(phone)
    new = _homes(phone)["H7"]
    assert new["position"] == 7 and new["consent"] is False, "a new home needs consent ticked on purpose"

    phone.toggle(key=f"w_hcon_{rev}_H7").set_value(True).run()
    _ok(phone)
    assert _homes(phone)["H7"]["consent"] is True

    phone.button(key="rm_home_H7").click().run()
    _ok(phone)
    assert "H7" not in _homes(phone)


def test_editing_a_home_card_clears_old_results(phone):
    _goto(phone, "Investigate")
    phone.button(key="ai-run").click().run()
    assert phone.session_state["result"] is not None
    _goto(phone, "Street")
    rev = phone.session_state["street_rev"]
    phone.number_input(key=f"w_hpos_{rev}_H6").set_value(8).run()
    _ok(phone)
    assert phone.session_state["result"] is None


def test_phone_street_diagram_is_compact(phone):
    import json

    fig = json.loads(phone.get("plotly_chart")[0].proto.spec)
    assert fig["layout"]["height"] <= 240


# ------------------------------------------------------------------ step 2: upload
def _consent_boxes(at: AppTest) -> list[str]:
    return [cb.key for cb in at.checkbox if cb.key and cb.key.startswith("w_consent_")]


def test_desktop_upload_shows_every_home(desktop):
    _goto(desktop, "Upload")
    _ok(desktop)
    assert len(_consent_boxes(desktop)) == 6


def test_phone_upload_shows_one_home_at_a_time(phone):
    _goto(phone, "Upload")
    _ok(phone)
    rev = phone.session_state["street_rev"]
    assert _consent_boxes(phone) == [f"w_consent_{rev}_H1"]
    phone.segmented_control(key=f"w_up_home_{rev}").set_value("H3").run()
    _ok(phone)
    assert _consent_boxes(phone) == [f"w_consent_{rev}_H3"]
    assert "ai-read-all" in {b.key for b in phone.button}, "Read all with Gemini stays"


def test_tapping_the_selected_home_keeps_it_selected(phone):
    _goto(phone, "Upload")
    rev = phone.session_state["street_rev"]
    picker = phone.segmented_control(key=f"w_up_home_{rev}")
    picker.set_value("H3").run()
    phone.segmented_control(key=f"w_up_home_{rev}").set_value(None).run()
    _ok(phone)
    assert phone.segmented_control(key=f"w_up_home_{rev}").value == "H3"


def test_phone_upload_flow_reads_and_adds_screenshots(phone):
    _goto(phone, "Upload")
    rev = phone.session_state["street_rev"]
    phone.segmented_control(key=f"w_up_home_{rev}").set_value("H3").run()
    phone.button(key="demo-H3").click().run()
    _ok(phone)
    phone.button(key="ai-read-all").click().run()
    _ok(phone)
    recs = phone.session_state["extractions"]["H3"]
    assert len(recs) == 2 and all(r["error"] is None for r in recs.values())
    name = sorted(recs)[0]
    phone.button(key=f"add_{rev}_H3_{name}").click().run()
    _ok(phone)
    assert phone.session_state["extractions"]["H3"][name]["added"]


def test_uploader_takes_phone_gallery_images_and_csv():
    from ui import pages

    assert {"png", "jpg", "jpeg", "csv"} <= set(pages.UPLOAD_TYPES)


# ------------------------------------------------------------------ step 3: timeline
def _figures(at: AppTest) -> list[tuple[dict, dict]]:
    import json

    return [(json.loads(p.proto.spec), json.loads(p.proto.config or "{}")) for p in at.get("plotly_chart")]


def _flat(node) -> list:
    out = []
    for child in getattr(node, "children", {}).values():
        out.append(child)
        out += _flat(child)
    return out


def test_timeline_opens_with_the_3d_street(phone):
    _goto(phone, "Timeline")
    _ok(phone)
    kinds = [getattr(e, "type", "") for e in _flat(phone.main)]
    metrics = next(i for i, e in enumerate(_flat(phone.main))
                   if getattr(e, "type", "") == "markdown" and "fd-metrics" in str(e.value))
    assert kinds.index("iframe") < metrics, "the twin comes before the metric cards"


def test_timeline_views_are_3d_landscape_and_2d_charts(phone):
    from ui import pages

    assert pages.TIMELINE_VIEWS == ("3D landscape", "2D charts")
    _goto(phone, "Timeline")
    assert phone.segmented_control(key="w_tl_view").value == "3D landscape"


def test_phone_timeline_uses_the_compact_landscape(phone):
    _goto(phone, "Timeline")
    _ok(phone)
    (fig, config), = _figures(phone)
    assert fig["layout"]["height"] == 430
    assert config.get("displayModeBar") is False


def test_phone_timeline_charts_are_compact_and_touch_friendly(phone):
    _goto(phone, "Timeline")
    phone.segmented_control(key="w_tl_view").set_value("2D charts").run()
    _ok(phone)
    figures = _figures(phone)
    assert len(figures) == 2
    for fig, config in figures:
        layout = fig["layout"]
        assert layout["height"] <= 340
        assert layout["legend"]["orientation"] == "h" and layout["legend"]["y"] < 0, "legend under the chart"
        assert layout["hovermode"] == "x unified"
        assert layout["margin"]["l"] <= 50 and layout["margin"]["r"] <= 12
        assert layout["xaxis"]["nticks"] <= 5
        assert layout["dragmode"] is False, "a finger on the chart scrolls the page"
        assert config.get("displayModeBar") is False


def test_desktop_timeline_charts_keep_their_size(desktop):
    _goto(desktop, "Timeline")
    desktop.segmented_control(key="w_tl_view").set_value("2D charts").run()
    _ok(desktop)
    (voltage, _), (power, _) = _figures(desktop)
    assert voltage["layout"]["height"] == 440 and power["layout"]["height"] == 480
    assert voltage["layout"]["legend"]["y"] > 1


# ------------------------------------------------------------------ step 4: investigate
def test_investigation_shows_twin_then_findings_then_tool_calls(phone):
    _goto(phone, "Investigate")
    phone.button(key="ai-run").click().run()
    _ok(phone)
    items = _flat(phone.main)

    def first(pred) -> int:
        return next(i for i, e in enumerate(items) if pred(e))

    twin_at = first(lambda e: getattr(e, "type", "") == "iframe")
    card_at = first(lambda e: getattr(e, "type", "") == "markdown" and "fd-card-title" in str(e.value))
    calls_at = first(lambda e: getattr(e, "type", "") == "expander"
                     and str(getattr(e, "label", "")).startswith("How the agent investigated"))
    metrics_at = first(lambda e: getattr(e, "type", "") == "markdown" and "fd-metrics" in str(e.value))
    log_at = first(lambda e: getattr(e, "type", "") == "status"
                   and str(getattr(e, "label", "")).startswith("Investigation complete"))
    assert twin_at < card_at < metrics_at < log_at < calls_at


# ------------------------------------------------------------------ step 5: reports
def _reports_with_notes(at: AppTest) -> AppTest:
    _goto(at, "Investigate")
    at.button(key="ai-run").click().run()
    _goto(at, "Reports")
    at.button(key="ai-notes-one").click().run()
    _ok(at)
    return at


def test_reports_pick_the_language_in_a_segmented_control(phone):
    at = _reports_with_notes(phone)
    assert not at.tabs, "one language at a time, no tabs"
    lang = at.segmented_control(key="w_note_lang")
    assert lang.value == "en" and lang.options == ["English", "Sinhala", "Tamil"]
    rev = at.session_state["street_rev"]
    assert at.segmented_control(key=f"w_report_home_{rev}").value == "H3", "the flagged home first"
    lang.set_value("si").run()
    _ok(at)
    notes = [m.value for m in at.markdown if "fd-note" in str(m.value)]
    assert len(notes) == 1
    assert any("native speakers" in str(cap.value) for cap in at.caption)


def test_reports_keep_all_three_downloads(phone):
    at = _reports_with_notes(phone)
    assert len(at.get("download_button")) == 3


def test_reports_with_no_findings_skip_the_notes_but_keep_the_report(phone):
    _goto(phone, "Investigate")
    phone.button(key="ai-run").click().run()
    phone.session_state["result"] = {**phone.session_state["result"], "findings": []}
    _goto(phone, "Reports")
    _ok(phone)
    assert any("No homes to write notes for" in i.value for i in phone.info)
    assert len(phone.get("download_button")) == 3


def test_a_failed_action_points_to_reset_on_step_one(monkeypatch):
    from ui import state
    said = []
    monkeypatch.setattr(state, "remember_error", lambda where, exc: None)
    monkeypatch.setattr(state, "flash", lambda kind, message: said.append(message))
    state.safe_callback("test")(lambda: 1 / 0)()
    assert said and "sidebar" not in said[0] and "Step 1" in said[0]


# ------------------------------------------------------------------ performance
@pytest.mark.parametrize("view", [None, "phone"])
def test_each_step_renders_at_most_one_3d_frame(offline, view):
    at = _loaded(view)
    _goto(at, "Investigate")
    at.button(key="ai-run").click().run()
    for step in STEPS:
        _goto(at, step)
        _ok(at)
        assert len(at.get("iframe")) <= 1, step


def test_reruns_never_call_gemini_or_the_agent(phone, monkeypatch):
    import ui.pages
    from feeder import gemini

    at = _reports_with_notes(phone)  # results and notes are in session state now

    def not_on_a_rerun(*args, **kwargs):
        raise AssertionError("Gemini or the agent ran without a button press")

    monkeypatch.setattr(gemini, "generate", not_on_a_rerun)
    monkeypatch.setattr(ui.pages, "run_investigation", not_on_a_rerun)
    for step in STEPS:
        _goto(at, step)
        _ok(at)
        at.run()  # a plain rerun, as a tap on any control causes
        _ok(at)
    assert at.session_state["result"] is not None and at.session_state["notes"]
