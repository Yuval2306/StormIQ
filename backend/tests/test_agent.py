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
