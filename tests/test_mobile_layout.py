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
