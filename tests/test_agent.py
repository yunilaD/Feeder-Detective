"""Agent wrapper: fallback behaviour and live tool-call reporting, without calling Gemini."""
from types import SimpleNamespace

from feeder import agent, config


def test_mock_mode_falls_back_to_rules_with_cross_check(demo_street, monkeypatch):
    monkeypatch.setattr(config, "MOCK", True)
    monkeypatch.setattr(agent.gemini, "cache_get", lambda kind, key: None)

    res = agent.run_investigation(demo_street["tl"], demo_street["meta"], demo_street["alarms"])

    assert res["source"] == "mock"
    assert res["engine"].startswith("rule-based")
    assert all(c["agree"] for c in res["cross_check"])


def test_live_run_reports_each_tool_call(demo_street, monkeypatch):
    # Arrange: pretend the ADK agent ran and called two tools
    monkeypatch.setattr(config, "MOCK", False)
    monkeypatch.setattr(agent.gemini, "cache_get", lambda kind, key: None)
    monkeypatch.setattr(agent.gemini, "cache_put", lambda *a, **k: None)

    async def fake_adk(user_msg, on_tool_call=None):
        for name, args in [("get_street_overview", {}), ("classify_trip", {"trip_id": "H5-1"})]:
            on_tool_call(name, args)
        return '{"summary": "s", "findings": [{"home": "H1", "cause": "no_trips", "observed": [], "estimated": []}]}'

    monkeypatch.setattr(agent, "_run_adk", fake_adk)
    seen = []

    # Act
    res = agent.run_investigation(demo_street["tl"], demo_street["meta"], demo_street["alarms"],
                                  on_tool_call=lambda name, args: seen.append((name, args)))

    # Assert
    assert res["source"] == "gemini"
    assert seen == [("get_street_overview", {}), ("classify_trip", {"trip_id": "H5-1"})]


def test_failing_callback_never_breaks_the_agent(demo_street, monkeypatch):
    monkeypatch.setattr(config, "MOCK", False)
    monkeypatch.setattr(agent.gemini, "cache_get", lambda kind, key: None)
    monkeypatch.setattr(agent.gemini, "cache_put", lambda *a, **k: None)

    async def fake_adk(user_msg, on_tool_call=None):
        on_tool_call("get_trip_list", {})
        return '{"summary": "s", "findings": []}'

    monkeypatch.setattr(agent, "_run_adk", fake_adk)

    def boom(name, args):
        raise RuntimeError("UI went away")

    res = agent.run_investigation(demo_street["tl"], demo_street["meta"], on_tool_call=boom)
    assert res["source"] == "gemini"


def test_event_function_calls_are_forwarded():
    seen = []
    event = SimpleNamespace(get_function_calls=lambda: [SimpleNamespace(name="get_trip_list", args=None),
                                                         SimpleNamespace(name="classify_trip",
                                                                         args={"trip_id": "H3-1"})])
    agent._report_calls(event, lambda n, a: seen.append((n, a)))
    assert seen == [("get_trip_list", {}), ("classify_trip", {"trip_id": "H3-1"})]
