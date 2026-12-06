"""Agent loop tests with a scripted fake model (no API key, no network)."""
from contextlib import contextmanager
from types import SimpleNamespace

import pytest
from anthropic.types import Message as ApiMessage
from anthropic.types import TextBlock, ToolUseBlock, Usage
from pydantic import SecretStr

from app.agent import runner
from app.agent.grounding import allowed_numbers, numbers_in, ungrounded
from app.config import get_settings


def _msg(content, stop):
    return ApiMessage(id="msg_x", type="message", role="assistant", model="claude-opus-5-5", content=content,
                      stop_reason=stop, stop_sequence=None, usage=Usage(input_tokens=10, output_tokens=5))


class FakeClient:
    def __init__(self, script):
        self.script, self.calls = list(script), []
        self.messages = SimpleNamespace(stream=self._stream)

    @contextmanager
    def _stream(self, **kw):
        self.calls.append(kw)
        msg = self.script.pop(0)
        yield FakeStream(msg)


class FakeStream:
    def __init__(self, msg):
        self.msg = msg

    def __iter__(self):
        return iter([SimpleNamespace(type="text", text=b.text) for b in self.msg.content if b.type == "text"])

    def get_final_message(self):
        return self.msg


@pytest.fixture
def fake(monkeypatch):
    def install(script):
        client = FakeClient(script)
        monkeypatch.setattr(runner, "_client", lambda: client)
        return client
    return install


def test_grounding_basics():
    allowed = allowed_numbers(['{"score": 71.1, "display": {"imperial": "96.5 in/yr", "metric": "245 cm/yr"}}'], ["top 5"])
    assert ungrounded("Miami scores 71.1; Buffalo gets 96.5 in (245 cm). Top 5.", allowed) == []
    assert ungrounded("Miami scores 72.4.", allowed) == ["72.4"]
    assert ungrounded("Rank 3 of 40, scale 0–100", allowed) == []
    assert [v for _, v in numbers_in("ציון 84.6 ו-1,234")] == [84.6, 1234.0]


def test_not_configured(monkeypatch):
    monkeypatch.setattr(get_settings(), "anthropic_api_key", None)
    ev = list(runner.run_turn(None, "hi"))
    assert ev[0]["type"] == "error" and ev[0]["code"] == "not_configured"


def test_tool_loop_ui_action_and_grounded_answer(fake):
    client = fake([
        _msg([ToolUseBlock(type="tool_use", id="t1", name="rank_hubs",
                           input={"lens": "strategic", "hazard": "HUR", "weights_preset": "default", "region": "any",
                                  "order": "highest", "top_n": 3}),
              ToolUseBlock(type="tool_use", id="t2", name="show_on_dashboard",
                           input={"action": "highlight", "hub_ids": ["MSY", "CHS", "MIA"], "lens": "strategic",
                                  "hazard": "HUR"})], "tool_use"),
        _msg([TextBlock(type="text", text="Top 3: New Orleans 84.6, Charleston 74.2, Miami 71.1.")], "end_turn"),
    ])
    ev = list(runner.run_turn(None, "Top 3 hurricane hubs?"))
    types = [e["type"] for e in ev]
    assert types[0] == "conversation" and "tool_status" in types and types[-1] == "done"
    assert any(e["type"] == "ui_action" and e["action"] == "highlight" for e in ev)
    assert ev[-1]["grounded"] is True and ev[-1]["revised"] is False
    # second call carried the tool results and a view-context system message, history verbatim
    roles = [m["role"] for m in client.calls[1]["messages"]]
    assert roles == ["user", "system", "assistant", "user"]
    assert client.calls[1]["tools"][0]["strict"] is True


def test_ungrounded_answer_gets_one_repair(fake):
    fake([
        _msg([TextBlock(type="text", text="Miami's hurricane score is 93.7.")], "end_turn"),
        _msg([ToolUseBlock(type="tool_use", id="t1", name="get_hub_risk", input={"hub_id": "MIA", "lens": "strategic"})],
             "tool_use"),
        _msg([TextBlock(type="text", text="Miami's hurricane score is 71.1 (High).")], "end_turn"),
    ])
    ev = list(runner.run_turn(None, "Miami hurricane?"))
    assert any(e["type"] == "revise" for e in ev)
    assert ev[-1]["type"] == "done" and ev[-1]["grounded"] and ev[-1]["revised"]


def test_daily_cap(fake, monkeypatch):
    fake([])
    monkeypatch.setattr(get_settings(), "daily_token_cap", 0)
    ev = list(runner.run_turn(None, "hi"))
    assert ev[0]["code"] == "daily_limit"


@pytest.fixture(autouse=True)
def _key(monkeypatch):
    monkeypatch.setattr(get_settings(), "anthropic_api_key", SecretStr("test"))


def test_cards_and_whole_turn_grounding(fake):
    fake([
        _msg([TextBlock(type="text", text="Checking 99.9 first."),
              ToolUseBlock(type="tool_use", id="t1", name="compare_hubs",
                           input={"hub_ids": ["MIA", "TPA"], "lens": "strategic"})], "tool_use"),
        _msg([TextBlock(type="text", text="Tampa is lower at 39.1.")], "end_turn"),
        _msg([TextBlock(type="text", text="Tampa is lower at 39.1.")], "end_turn"),
    ])
    ev = list(runner.run_turn(None, "Miami vs Tampa"))
    cards = [e for e in ev if e["type"] == "card"]
    assert len(cards) == 1 and cards[0]["tool"] == "compare_hubs" and "strategic" in cards[0]["data"]
    # the 99.9 streamed beside the tool call is checked too, so a repair happens
    assert any(e["type"] == "revise" for e in ev) and ev[-1]["grounded"]


def test_dev_model_streams_real_tool_cards(monkeypatch):
    monkeypatch.setattr(get_settings(), "anthropic_api_key", None)
    monkeypatch.setattr(get_settings(), "agent_dev_model", True)
    monkeypatch.setattr("app.agent.devmodel.time.sleep", lambda s: None)
    ev = list(runner.run_turn(None, "Compare Miami and Tampa"))
    assert any(e["type"] == "card" and e["tool"] == "compare_hubs" for e in ev)
    assert ev[-1]["type"] == "done" and ev[-1]["grounded"]


def test_what_if_tool():
    from app.agent.tools import run_tool
    r, err, _ = run_tool("what_if_weights", {"base_preset": "default", "top_n": 3,
                                             "multipliers": {"HUR": 1, "FLD": 2, "WIN": 1, "HEAT": 1, "COLD": 1}})
    assert not err and r["weights_after"]["FLD"] == 0.4 and len(r["hubs"]) == 3
    _, err, _ = run_tool("what_if_weights", {"base_preset": "default", "top_n": 3,
                                             "multipliers": {"HUR": 0, "FLD": 0, "WIN": 0, "HEAT": 0, "COLD": 0}})
    assert err


def test_storm_tools_match_score_inputs():
    from app.agent.tools import run_tool
    from app.services.strategic import strategic_view
    r, err, _ = run_tool("get_storm_history", {"hub_id": "TPA", "from_year": 1950, "to_year": 2025})
    assert not err
    hur = next(c for c in strategic_view("default").results["TPA"].hazards[__import__("app.scoring.methodology",
               fromlist=["Hazard"]).Hazard.HUR].contributions if c.key == "hu_passes_100km")
    assert sum(s["hurricane_force"] for s in r["storms"]) == r["hurricane_force_count"]
    assert hur.raw is not None and r["hurricane_force_count"] > 0
    r, err, _ = run_tool("shared_storms", {"hub_ids": ["JAX", "SAV"]})
    assert not err and r["pairs"][0]["shared_hurricane_force"] >= 1
    _, err, _ = run_tool("shared_storms", {"hub_ids": ["JAX"]})
    assert err


def test_tools_follow_dashboard_weights():
    from app.agent.tools import run_tool
    from app.scoring.methodology import Hazard
    base = {"lens": "strategic", "hazard": "COMPOSITE", "region": "any", "order": "highest", "top_n": 40}
    default, _, _ = run_tool("rank_hubs", {**base, "weights_preset": "dashboard"})
    assert default["weights_used"]["name"] == "default (selected on the dashboard)"
    only_heat = ("default", {Hazard.HEAT: 1.0})
    heat, _, _ = run_tool("rank_hubs", {**base, "weights_preset": "dashboard"}, only_heat)
    assert heat["weights_used"]["pct"]["HEAT"] == 100.0 and heat["weights_used"]["name"].startswith("custom")
    by_heat, _, _ = run_tool("rank_hubs", {**base, "hazard": "HEAT", "weights_preset": "default"})
    assert [h["hub_id"] for h in heat["hubs"][:5]] == [h["hub_id"] for h in by_heat["hubs"][:5]]
    named, _, _ = run_tool("rank_hubs", {**base, "weights_preset": "equal"}, only_heat)  # a named preset wins
    assert named["weights_used"]["pct"]["HEAT"] == 20.0
    # single-hub and comparison composites use the dashboard weights too
    one, _, _ = run_tool("get_hub_risk", {"hub_id": "PHX", "lens": "strategic"}, only_heat)
    assert one["strategic"]["composite"]["score"] == one["strategic"]["hazards"]["HEAT"]["score"]
    cmp_, _, _ = run_tool("compare_hubs", {"hub_ids": ["PHX", "MIA"], "lens": "strategic"}, only_heat)
    assert cmp_["composite_weights_used"]["pct"]["HEAT"] == 100.0
    # the selection is bound per call only
    after, _, _ = run_tool("rank_hubs", {**base, "weights_preset": "dashboard"})
    assert after["weights_used"] == default["weights_used"]


def test_tool_inputs_are_schema_validated():
    from app.agent.tools import run_tool
    r, err, _ = run_tool("rank_hubs", {"lens": "strategic", "hazard": "TORNADO", "weights_preset": "default",
                                       "region": "any", "order": "highest", "top_n": 5})
    assert err and r["error"] == "invalid input"
    r, err, _ = run_tool("get_hub_risk", {"hub_id": "MIA", "lens": "strategic", "extra": 1})   # extra="forbid"
    assert err and r["error"] == "invalid input"
    r, err, _ = run_tool("get_hub_risk", {"hub_id": "XXX", "lens": "strategic"})               # semantic check
    assert err and "unknown hub" in r["error"]
