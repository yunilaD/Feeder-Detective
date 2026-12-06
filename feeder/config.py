"""All settings in one place. Values come from the .env file (see .env.example)."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _flag(name: str, default: str) -> bool:
    return os.getenv(name, default).strip().lower() in ("1", "true", "yes", "on")


GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip()
USE_CACHE = _flag("FEEDER_USE_CACHE", "1")

HAS_KEY = bool(GOOGLE_API_KEY) and not GOOGLE_API_KEY.startswith("paste-")
# Mock mode: no live Gemini calls. Cached answers are still used if present.
MOCK = _flag("FEEDER_MOCK", "0") or not HAS_KEY

# Paths
DATA_DIR = ROOT / "data"
CACHE_DIR = DATA_DIR / "cache"
SAMPLE_DIR = DATA_DIR / "sample" / "street_demo"
REAL_DIR = DATA_DIR / "real"

# Electrical reference values (configurable - verify against the current official source)
NOMINAL_V = 230.0
UPPER_LIMIT_V = float(os.getenv("FEEDER_UPPER_LIMIT_V", "243.8"))
LOWER_LIMIT_V = float(os.getenv("FEEDER_LOWER_LIMIT_V", "216.2"))
LIMIT_SOURCE = (
    "Reference band 230 V +/- 6% (216.2 V to 243.8 V) as used by PUCSL for LV supply. "
    "Configurable; verify against the current official PUCSL document before relying on it."
)

# Timeline
INTERVAL_MIN = 5
TIMEZONE_NOTE = "All times are local Sri Lanka time (Asia/Colombo, UTC+5:30)."
# Trips on different homes within this window count as 'together'
SIMULTANEITY_MIN = 10
# Fewer homes than this with data at a moment -> insufficient evidence
MIN_HOMES_FOR_COMPARISON = 3


def mode_label() -> str:
    if not MOCK:
        return f"Live Gemini ({GEMINI_MODEL})" + (" + cache" if USE_CACHE else "")
    return "Mock mode (cached Gemini answers only)" if USE_CACHE else "Mock mode"
