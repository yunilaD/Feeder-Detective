"""The ADK detective agent. It investigates by calling the six tools in analysis.py,
then writes findings that separate Observed facts from Estimated conclusions.

Owner: B (AI engineer).

Safety net:
  * The whole result is cached (data/cache/agent/), so the demo works after credits end.
  * In mock mode, or if anything fails, it falls back to the rule-based engine.
  * Its findings are always cross-checked against the rule-based engine.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
from typing import Callable

import pandas as pd

from . import analysis, config, gemini

PROMPT_VERSION = "v1"

INSTRUCTION = """You are Feeder Detective, a careful power-distribution engineer.
Rooftop solar inverters on one street sometimes switch themselves off at midday.
For each home, decide the LIKELY cause using ONLY evidence returned by your tools:

- street_voltage: the home switched off with voltage at or above the upper reference limit,
  usually together with neighbours at the far end of the line. Fixed by the electricity distributor.
- inverter_settings: the home switched off below the limit while a neighbour at a HIGHER voltage
  kept running at the same moment. Likely its protection is set too strictly. Only a registered
  installer may change it, and only with the distributor's written permission.
- insufficient_evidence: not enough homes or readings to compare.
- no_trips: the home never switched off.

Method: call get_voltage_limits and get_street_overview first, then get_trip_list. For trips,
use get_neighbour_snapshot and classify_trip, and estimate_energy_loss for lost energy.
For homes with many trips, investigating the first one or two trips is enough.

Rules you never break:
- Say "likely", never "confirmed". The distributor confirms causes on site.
- Never tell anyone to change inverter settings.
- Never invent measurements. Every number must come from a tool result.
- "observed" = facts read from the data. "estimated" = your conclusions and energy estimates.

Reply with ONLY a JSON object, no other text:
{"summary": "<2 sentences for the whole street>",
 "findings": [{"home": "H1", "cause": "no_trips|street_voltage|inverter_settings|insufficient_evidence",
               "observed": ["..."], "estimated": ["..."]}]}
Include every home in the street overview.
"""

# Shared state for the tool functions during one run
_CTX: dict = {}


def _log(tool: str, args: dict, result):
    _CTX["trace"].append({"tool": tool, "args": args, "result": result})
    return result


# ---- Tools exposed to the agent (plain functions with type hints + docstrings)
def get_voltage_limits() -> dict:
    """Return the voltage reference limits (nominal, upper, lower) and their source."""
    return _log("get_voltage_limits", {}, analysis.voltage_limits(_CTX["upper"]))


def get_street_overview() -> dict:
    """Return every home on the street: position from the transformer (1 = nearest), system size,
    maximum voltage, minutes above the upper limit and number of switch-offs (trips)."""
    return _log("get_street_overview", {},
                analysis.street_overview(_CTX["tl"], _CTX["meta"], _CTX["upper"]))


def get_trip_list() -> dict:
    """Return every switch-off (trip): trip_id, home, start, end, duration, voltage at trip, alarm text."""
    return _log("get_trip_list", {}, {"trips": _CTX["trips"]})


def get_neighbour_snapshot(timestamp: str) -> dict:
    """Return voltage, power and state (running / switched off) of every home at one moment.
    timestamp format: 'YYYY-MM-DD HH:MM'."""
    return _log("get_neighbour_snapshot", {"timestamp": timestamp},
                analysis.neighbour_snapshot(_CTX["tl"], timestamp))


def classify_trip(trip_id: str) -> dict:
    """Apply the engineering rules to one trip (e.g. 'H5-1') and return the likely cause with
    observed evidence."""
    trip = next((t for t in _CTX["trips"] if t["trip_id"] == trip_id), None)
    res = {"error": f"unknown trip_id {trip_id}"} if trip is None else \
        analysis.classify_trip(_CTX["tl"], trip, _CTX["upper"])
    return _log("classify_trip", {"trip_id": trip_id}, res)


def estimate_energy_loss(trip_id: str) -> dict:
    """Estimate solar energy (kWh) not produced during one trip, from neighbours that kept running."""
    trip = next((t for t in _CTX["trips"] if t["trip_id"] == trip_id), None)
    res = {"error": f"unknown trip_id {trip_id}"} if trip is None else \
        analysis.estimate_energy_loss(_CTX["tl"], trip, _CTX["meta"])
    return _log("estimate_energy_loss", {"trip_id": trip_id}, res)


TOOLS = [get_voltage_limits, get_street_overview, get_trip_list,
         get_neighbour_snapshot, classify_trip, estimate_energy_loss]


ToolCallback = Callable[[str, dict], None]


def _report_calls(event, on_tool_call: ToolCallback | None) -> None:
    """Forward the function calls in one ADK event to the UI as (tool name, args)."""
    if on_tool_call is None:
        return
    for call in event.get_function_calls() or []:
        on_tool_call(call.name, dict(call.args or {}))


def _safe(on_tool_call: ToolCallback | None) -> ToolCallback | None:
    """Wrap the UI callback so a display problem can never stop the investigation."""
    if on_tool_call is None:
        return None

    def call(name: str, args: dict) -> None:
        try:
            on_tool_call(name, args)
        except Exception:  # noqa: BLE001 - display only
            pass
    return call


async def _run_adk(user_msg: str, on_tool_call: ToolCallback | None = None) -> str:
    from google.adk.agents import Agent
    from google.adk.runners import InMemoryRunner
    from google.genai import types

    os.environ.setdefault("GOOGLE_API_KEY", config.GOOGLE_API_KEY)
    os.environ.setdefault("GOOGLE_GENAI_USE_VERTEXAI", "FALSE")
    agent = Agent(name="feeder_detective", model=config.GEMINI_MODEL,
                  description="Investigates rooftop solar switch-offs on one street.",
                  instruction=INSTRUCTION, tools=TOOLS)
    runner = InMemoryRunner(agent=agent, app_name="feeder_detective")
    session = await runner.session_service.create_session(app_name="feeder_detective", user_id="team")
    final = ""
    async for event in runner.run_async(
            user_id="team", session_id=session.id,
            new_message=types.Content(role="user", parts=[types.Part(text=user_msg)])):
        _report_calls(event, on_tool_call)
        if event.is_final_response() and event.content and event.content.parts:
            final = "".join(p.text or "" for p in event.content.parts)
    return final


def _parse(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("agent answer could not be parsed")
    data = json.loads(m.group(0))
    if "findings" not in data:
        raise ValueError("agent answer has no findings")
    return data


def _finalise(agent_data: dict, rules: dict) -> dict:
    """Fill labels / who_fixes / kWh from the rule engine and add the cross-check."""
    by_home = {f["home"]: f for f in rules["findings"]}
    findings = []
    for f in agent_data["findings"]:
        cause = f.get("cause") if f.get("cause") in analysis.CAUSES else "insufficient_evidence"
        r = by_home.get(f.get("home"), {})
        findings.append({
            "home": f.get("home"),
            "cause": cause,
            "label": analysis.CAUSES[cause]["label"],
            "who_fixes": analysis.CAUSES[cause]["who_fixes"],
            "trip_count": r.get("trip_count", 0),
            "kwh_lost": r.get("kwh_lost", 0.0),
            "observed": f.get("observed", []),
            "estimated": f.get("estimated", []),
        })
    return {**rules, "engine": "ADK agent", "summary": agent_data.get("summary", rules["summary"]),
            "findings": findings}


def cross_check(result: dict, rules: dict) -> list[dict]:
    rule_causes = {f["home"]: f["cause"] for f in rules["findings"]}
    return [{"home": f["home"], "agent": f["cause"], "rules": rule_causes.get(f["home"]),
             "agree": f["cause"] == rule_causes.get(f["home"])} for f in result["findings"]]


def run_investigation(tl: pd.DataFrame, meta: dict, alarms: pd.DataFrame | None = None,
                      upper: float | None = None, on_tool_call: ToolCallback | None = None) -> dict:
    """Run the ADK agent (or its cache, or the rule-based fallback) on one street.
    `on_tool_call(name, args)` is called for each live agent tool call, as it happens."""
    upper = upper or config.UPPER_LIMIT_V
    rules = analysis.investigate(tl, meta, alarms, upper)
    trips = analysis.trip_list(tl, alarms)
    key = gemini.cache_key("agent", PROMPT_VERSION, upper, INSTRUCTION,
                           tl.to_csv(index=False), json.dumps(meta, sort_keys=True))

    cached = gemini.cache_get("agent", key)
    if cached is not None:
        result = {**cached, "source": "cache"}
    elif config.MOCK:
        result = {**rules, "engine": "rule-based (mock mode)", "source": "mock", "trace": [],
                  "note": "No Gemini key: showing the rule-based engine. Add a key to run the ADK agent."}
    else:
        _CTX.clear()
        _CTX.update(tl=tl, meta=meta, upper=upper, trips=trips, trace=[])
        try:
            text = asyncio.run(_run_adk(
                f"Investigate the street '{meta.get('street_name')}' on {meta.get('date')}. "
                "Return the JSON findings for every home.", _safe(on_tool_call)))
            result = {**_finalise(_parse(text), rules), "source": "gemini", "trace": _CTX["trace"]}
            gemini.cache_put("agent", key, result, {"street": meta.get("street_name")})
        except Exception as e:  # noqa: BLE001 - demo must never crash
            result = {**rules, "engine": "rule-based (agent failed)", "source": "fallback",
                      "trace": _CTX.get("trace", []), "note": f"Agent error: {e}. Showing rule-based engine."}
    result["cross_check"] = cross_check(result, rules)
    return result
