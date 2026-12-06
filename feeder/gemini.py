"""Gemini calls with a disk cache.

Order of lookup for every call:
  1. data/cache/<kind>/<hash>.json  (if FEEDER_USE_CACHE=1)  -> source "cache"
  2. mock answer                    (if mock mode)           -> source "mock"
  3. live Gemini call, saved to the cache                    -> source "gemini"

The cache key does NOT include the model name, so cached answers keep working
even if you switch models or lose your key after the credit window.
Delete a file in data/cache/ to force a fresh call.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any

from . import config

_client = None


def client():
    global _client
    if _client is None:
        from google import genai
        _client = genai.Client(api_key=config.GOOGLE_API_KEY)
    return _client


def cache_key(*parts: Any) -> str:
    h = hashlib.sha256()
    for p in parts:
        h.update(p if isinstance(p, bytes) else str(p).encode("utf-8"))
        h.update(b"\x00")
    return h.hexdigest()[:24]


def cache_get(kind: str, key: str):
    path = config.CACHE_DIR / kind / f"{key}.json"
    if config.USE_CACHE and path.exists():
        return json.loads(path.read_text(encoding="utf-8"))["response"]
    return None


def cache_put(kind: str, key: str, response: Any, meta: dict | None = None) -> None:
    path = config.CACHE_DIR / kind / f"{key}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"model": config.GEMINI_MODEL, "saved_at": datetime.now().isoformat(timespec="seconds"),
               "meta": meta or {}, "response": response}
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str), encoding="utf-8")


def generate(prompt: str, *, images: list[tuple[bytes, str]] | None = None, schema=None,
             kind: str = "text", mock: Any = None, temperature: float = 0.2) -> tuple[Any, str]:
    """Call Gemini. `images` is a list of (bytes, mime_type). `schema` is a Pydantic model for
    structured JSON output. Returns (answer, source) where source is cache / mock / gemini."""
    images = images or []
    key = cache_key(kind, prompt, *[b for b, _ in images], schema.__name__ if schema else "")
    cached = cache_get(kind, key)
    if cached is not None:
        return cached, "cache"
    if config.MOCK:
        return mock, "mock"

    from google.genai import types

    contents = [types.Part.from_bytes(data=b, mime_type=m) for b, m in images] + [prompt]
    cfg = types.GenerateContentConfig(temperature=temperature)
    if schema is not None:
        cfg.response_mime_type = "application/json"
        cfg.response_schema = schema
    resp = client().models.generate_content(model=config.GEMINI_MODEL, contents=contents, config=cfg)
    answer = json.loads(resp.text) if schema is not None else resp.text
    cache_put(kind, key, answer, {"prompt_start": prompt[:120]})
    return answer, "gemini"
