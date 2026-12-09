"""Files a public repository needs: the project's own licence, and the bundled three.js licence."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_project_is_mit_licensed_by_the_team():
    text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert text.startswith("MIT License")
    assert "Copyright (c) 2026 Feeder Detective team" in text


def test_three_js_keeps_its_own_licence():
    assert "three.js authors" in (ROOT / "street3d" / "THREE_LICENSE.txt").read_text(encoding="utf-8")
