"""Create the synthetic 6-home demo street and two fake inverter-app screenshots.

    python scripts/make_sample_data.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from feeder import config  # noqa: E402
from feeder.sample import generate_street, render_demo_screenshots  # noqa: E402

if __name__ == "__main__":
    out = generate_street(config.SAMPLE_DIR)
    shots = render_demo_screenshots(out, "H3")
    print(f"Synthetic street written to {out}")
    for s in shots:
        print(f"Demo screenshot: {s}")
