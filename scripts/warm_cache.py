"""Run every Gemini call once and save the answers in data/cache/ (do this during the credit window).

    python scripts/warm_cache.py                       # synthetic demo street
    python scripts/warm_cache.py data/real/street1     # a real street folder

Reads every screenshot in <street>/screenshots/, runs the ADK agent, and writes Sinhala and
Tamil notes for every home. Then commit data/cache/.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from feeder import config  # noqa: E402
from feeder.agent import run_investigation  # noqa: E402
from feeder.reader import read_screenshot  # noqa: E402
from feeder.reports import homeowner_note  # noqa: E402
from feeder.timeline import build_timeline, load_street  # noqa: E402

MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}

if __name__ == "__main__":
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else config.SAMPLE_DIR
    print(f"Mode: {config.mode_label()}")
    if config.MOCK:
        print("WARNING: mock mode - nothing new will be cached. Add GOOGLE_API_KEY to .env and set FEEDER_MOCK=0.")

    shots = folder / "screenshots"
    for img in sorted(shots.glob("*")) if shots.exists() else []:
        if img.suffix.lower() in MIME:
            data, src = read_screenshot(img.read_bytes(), MIME[img.suffix.lower()])
            print(f"[reader:{src}] {img.name}: {len(data['readings'])} readings, {len(data['alarms'])} alarms")

    street = load_street(folder)
    tl = build_timeline(street["readings"], street["meta"])
    result = run_investigation(tl, street["meta"], street["alarms"])
    print(f"[agent:{result['source']}] {result['engine']}: {result['summary']}")
    if result.get("note"):
        print("   ", result["note"])
    for c in result["cross_check"]:
        print(f"    {c['home']}: agent={c['agent']} rules={c['rules']} {'OK' if c['agree'] else 'DIFFERENT'}")

    synthetic = bool(street["meta"].get("synthetic"))
    for f in result["findings"]:
        for lang in ("si", "ta"):
            _, src = homeowner_note(f, lang, synthetic)
            print(f"[translate:{src}] {f['home']} {lang}")
    print("Done. Commit data/cache/ so the demo works offline.")
