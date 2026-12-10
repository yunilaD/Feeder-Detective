"""No real inverter or monitoring-app brand names in the project (hackathon rule: no real brands).
The synthetic demo screenshots carry a made-up app name instead."""
import re
import subprocess
from pathlib import Path

from feeder import sample

ROOT = Path(__file__).resolve().parent.parent
BRANDS = re.compile(r"\b(SolarView|Huawei|FusionSolar|Growatt|SolarEdge|Solis|Fronius|GoodWe|Sungrow|Deye)\b",
                    re.IGNORECASE)
SKIP = {"tests/test_brand_names.py", "street3d/three.min.js"}  # this list itself; minified vendor code
BINARY = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico", ".pdf")


def test_demo_screenshots_use_a_made_up_app_name():
    assert sample.DEMO_APP_NAME == "Demo inverter app (synthetic)"
    assert not BRANDS.search(sample.DEMO_APP_NAME)


def test_no_real_brand_names_in_tracked_text_files():
    files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
    hits = []
    for name in filter(None, files):
        if name in SKIP or name.lower().endswith(BINARY):
            continue
        path = ROOT / name
        if not path.is_file():
            continue
        for n, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            if BRANDS.search(line):
                hits.append(f"{name}:{n}: {line.strip()[:80]}")
    assert not hits, hits
