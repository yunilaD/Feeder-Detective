"""Run the investigation in the terminal (no web app).

    python scripts/run_cli.py                      # synthetic demo street, rule-based
    python scripts/run_cli.py data/real/street1    # another street folder
    python scripts/run_cli.py --agent              # use the ADK agent (needs key or cache)
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from feeder import config  # noqa: E402
from feeder.analysis import investigate  # noqa: E402
from feeder.timeline import build_timeline, load_street  # noqa: E402

if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    folder = Path(args[0]) if args else config.SAMPLE_DIR
    street = load_street(folder)
    tl = build_timeline(street["readings"], street["meta"])
    if "--agent" in sys.argv:
        from feeder.agent import run_investigation
        result = run_investigation(tl, street["meta"], street["alarms"])
    else:
        result = investigate(tl, street["meta"], street["alarms"])

    print(f"\n{street['meta'].get('street_name')}  |  engine: {result['engine']}  |  {config.mode_label()}")
    print(result["summary"], "\n")
    for f in result["findings"]:
        print(f"{f['home']}: {f['label']}  (trips: {f['trip_count']}, kWh lost: {f['kwh_lost']})")
        for o in f["observed"]:
            print(f"    [Observed]  {o}")
        for e in f["estimated"]:
            print(f"    [Estimated] {e}")
    if "--json" in sys.argv:
        print(json.dumps(result, indent=2, default=str))
