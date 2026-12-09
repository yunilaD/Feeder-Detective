"""Browser test of the whole demo on phones (390 x 844 and 360 x 800, touch) and at 1920 x 1080.

It starts its own Streamlit server in offline mode (FEEDER_MOCK=1, no Gemini calls), loads the
synthetic demo street and walks through all 5 steps, checking on each one:
  - no Python error and no "Something went wrong" message
  - no horizontal scroll (document.documentElement.scrollWidth <= window.innerWidth)
  - the 3D street frame loads (window.__street3dReady === true inside the iframe) on Steps 3 and 4

Screenshots are always taken. They are written to docs/screenshots/mobile/ (phones) and
docs/screenshots/ (desktop) only when FD_SCREENSHOTS=1, so a normal test run leaves the repo clean:

    FD_SCREENSHOTS=1 python -m pytest tests/test_mobile.py

Skipped when Playwright or its Chromium browser is not installed
(pip install -r requirements-dev.txt && python -m playwright install chromium).
"""
from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Callable

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs" / "screenshots"
STEPS = ("Street", "Upload", "Timeline", "Investigate", "Reports")
DEMO_LABEL = "Try the demo street (synthetic data)"
PHONE_AGENT = ("Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) "
               "Chrome/126.0.0.0 Mobile Safari/537.36")
SERVER_START_S = 90
SERVER_TRIES = 3
LOG_TAIL_CHARS = 3_000
STEP_TIMEOUT_MS = 60_000
SETTLE_MS = 1_200  # charts and the 3D street draw a moment after Streamlit's rerun ends
AFTER_ACTIONS = ("Investigate", "Reports")  # their main screenshot shows the findings and the notes
# Draw WebGL (the 3D street and landscape) on the GPU when there is one, which makes the walk about
# 3 times faster; without a GPU Chromium falls back to software drawing (slower, same result).
CHROMIUM_ARGS = ["--ignore-gpu-blocklist", "--enable-gpu"] + (["--use-angle=d3d11"] if sys.platform == "win32" else [])

Save = Callable[[sync_api.Page, str], None]


# ------------------------------------------------------------------ fixtures
def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _healthy(url: str, proc: subprocess.Popen) -> bool:
    """True once the server answers; False if it exited first. Raises if it never starts."""
    deadline = time.monotonic() + SERVER_START_S
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(f"{url}/_stcore/health", timeout=2) as resp:
                if resp.status == 200:
                    return True
        except OSError:
            time.sleep(0.5)
    raise RuntimeError(f"Streamlit did not start within {SERVER_START_S} s")


def _stop(proc: subprocess.Popen) -> None:
    proc.terminate()
    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        proc.kill()


def _log_tail(log_path: Path) -> str:
    return log_path.read_text(encoding="utf-8", errors="replace")[-LOG_TAIL_CHARS:]


def _launch(log, log_path: Path) -> tuple[subprocess.Popen, str]:
    """Start Streamlit in offline mode on a free port. Another program can take the port between
    picking it and Streamlit binding it, so a server that exits during start-up gets a new port."""
    for _ in range(SERVER_TRIES):
        port = _free_port()
        cmd = [sys.executable, "-m", "streamlit", "run", str(ROOT / "app.py"), "--server.headless", "true",
               "--server.address", "127.0.0.1", "--server.port", str(port), "--server.fileWatcherType", "none",
               "--browser.gatherUsageStats", "false"]
        proc = subprocess.Popen(cmd, cwd=ROOT, env={**os.environ, "FEEDER_MOCK": "1"},
                                stdout=log, stderr=subprocess.STDOUT)
        url = f"http://127.0.0.1:{port}"
        try:
            if _healthy(url, proc):
                return proc, url
        except RuntimeError as exc:
            _stop(proc)
            raise RuntimeError(f"{exc}. Server log:\n{_log_tail(log_path)}") from exc
        _stop(proc)
    raise RuntimeError(f"Streamlit exited during start-up {SERVER_TRIES} times. Server log:\n"
                       f"{_log_tail(log_path)}")


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    log_path = tmp_path_factory.mktemp("streamlit") / "server.log"
    with log_path.open("w", encoding="utf-8") as log:
        proc, url = _launch(log, log_path)
        try:
            yield url
        finally:
            _stop(proc)


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        try:
            chromium = p.chromium.launch(args=CHROMIUM_ARGS)
        except sync_api.Error as exc:
            pytest.skip(f"Chromium for Playwright is not installed: {exc}")
        yield chromium
        chromium.close()


@pytest.fixture()
def save(tmp_path) -> Callable[[Path], Save]:
    """save(folder)(page, name): a viewport screenshot, kept in the docs only with FD_SCREENSHOTS=1."""
    keep = os.environ.get("FD_SCREENSHOTS") == "1"

    def into(folder: Path) -> Save:
        target = folder if keep else tmp_path
        target.mkdir(parents=True, exist_ok=True)
        return lambda page, name: page.screenshot(path=str(target / name))

    return into


# ------------------------------------------------------------------ helpers
def _press(page, label: str | re.Pattern, touch: bool, scope: str = "button") -> None:
    target = page.locator(scope, has_text=label).first
    target.scroll_into_view_if_needed()
    target.tap() if touch else target.click()


def _wait_for_step(page, index: int) -> None:
    """The Back/Next row is drawn last, so once it is there the step has finished rendering."""
    step = STEPS[index]
    nav = f".st-key-next_{step}" if index + 1 < len(STEPS) else f".st-key-back_{step}"
    page.locator(nav).wait_for(timeout=STEP_TIMEOUT_MS)
    page.wait_for_timeout(SETTLE_MS)


def _check_page(page, where: str) -> None:
    assert page.locator('[data-testid="stException"]').count() == 0, f"Python error on {where}"
    assert page.get_by_text("Something went wrong").count() == 0, f"error message on {where}"
    wide, inner = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
    assert wide <= inner, f"horizontal scroll on {where}: {wide} > {inner}"


def _check_twin(page, where: str) -> None:
    frame = page.locator("iframe").first.element_handle(timeout=STEP_TIMEOUT_MS).content_frame()
    frame.wait_for_function("window.__street3dReady === true", timeout=STEP_TIMEOUT_MS)
    assert not frame.evaluate("window.__street3dError || null"), f"3D street error on {where}"


def _top(page) -> None:
    """Back to the header. Streamlit scrolls its own container, so window.scrollTo alone is not enough."""
    page.evaluate("document.querySelector('.fd-header').scrollIntoView({block: 'start'})")
    page.wait_for_timeout(300)


def _show(page, selector: str) -> None:
    page.locator(selector).first.scroll_into_view_if_needed()
    page.evaluate(f"document.querySelector('{selector}').scrollIntoView({{block: 'start'}})")
    page.wait_for_timeout(500)


def _step_actions(page, step: str, touch: bool, shot: Callable[[str], None]) -> None:
    """What a visitor does on each step before moving on."""
    if step == "Timeline":
        _check_twin(page, step)
        _show(page, ".st-key-card-twin")
        shot("twin")
        _press(page, "2D charts", touch, scope='[class*="st-key-w_tl_view"] button')
        page.locator(".st-key-card-chart-voltage").wait_for(timeout=STEP_TIMEOUT_MS)
        page.wait_for_timeout(SETTLE_MS)
        _check_page(page, "Timeline, 2D charts")
        _show(page, ".st-key-card-chart-voltage")
        shot("charts")
    elif step == "Investigate":
        _press(page, "Run AI investigation", touch)
        page.locator(".st-key-card-summary").wait_for(timeout=STEP_TIMEOUT_MS)
        page.wait_for_timeout(SETTLE_MS)
        _check_page(page, "Investigate, after the run")
        _check_twin(page, step)
        _show(page, ".st-key-card-twin")
        shot("twin")
    elif step == "Reports":
        _press(page, re.compile(r"Write notes for H\d+"), touch)  # the first flagged home
        page.locator(".fd-note").wait_for(timeout=STEP_TIMEOUT_MS)
        _press(page, "Sinhala", touch, scope=".st-key-w_note_lang button")
        page.wait_for_timeout(SETTLE_MS)
        _check_page(page, "Reports, Sinhala note")


def _walk(page, url: str, touch: bool, save: Save, prefix: str) -> None:
    js_errors: list[str] = []
    page.on("pageerror", lambda exc: js_errors.append(str(exc)))
    page.goto(url, wait_until="domcontentloaded")
    _press(page, DEMO_LABEL, touch)
    for i, step in enumerate(STEPS):
        _wait_for_step(page, i)
        _check_page(page, step)
        name = f"{prefix}{i + 1}-{step.lower()}"
        if step not in AFTER_ACTIONS:
            _top(page)
            save(page, f"{name}.png")
        _step_actions(page, step, touch, lambda part, name=name: save(page, f"{name}-{part}.png"))
        if step in AFTER_ACTIONS:
            _top(page)
            save(page, f"{name}.png")
        if i + 1 < len(STEPS):
            _press(page, f"Next: {STEPS[i + 1]}", touch)
    assert not js_errors, js_errors


# ------------------------------------------------------------------ tests
@pytest.mark.parametrize("width, height", [(390, 844), (360, 800)], ids=["390x844", "360x800"])
def test_phone_walkthrough(server, browser, save, width, height):
    context = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=2,
                                  is_mobile=True, has_touch=True, user_agent=PHONE_AGENT)
    try:
        _walk(context.new_page(), server, touch=True, save=save(DOCS / "mobile"), prefix=f"{width}-")
    finally:
        context.close()


def test_desktop_walkthrough(server, browser, save):
    context = browser.new_context(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
    try:
        _walk(context.new_page(), server, touch=False, save=save(DOCS), prefix="")
    finally:
        context.close()
