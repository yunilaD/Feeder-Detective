"""Shared fixtures: one synthetic street generated into a temp folder per test session."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from feeder import analysis  # noqa: E402
from feeder.sample import generate_street  # noqa: E402
from feeder.timeline import build_timeline, load_street  # noqa: E402


@pytest.fixture(scope="session")
def demo_street(tmp_path_factory):
    folder = generate_street(tmp_path_factory.mktemp("demo_street"))
    s = load_street(folder)
    s["tl"] = build_timeline(s["readings"], s["meta"])
    return s


@pytest.fixture(scope="session")
def demo_result(demo_street):
    return analysis.investigate(demo_street["tl"], demo_street["meta"], demo_street["alarms"])


@pytest.fixture()
def offline(monkeypatch):
    """Offline mode for app tests: no Gemini calls, and the disk cache is neither read nor written."""
    from feeder import config, gemini

    monkeypatch.setattr(config, "MOCK", True)
    monkeypatch.setattr(gemini, "cache_get", lambda kind, key: None)
    monkeypatch.setattr(gemini, "cache_put", lambda *a, **k: None)
