"""Agent turn runner: manual streaming tool loop over the Anthropic Messages API.

Yields UI events (dicts) that the API layer serialises as SSE:
  conversation · tool_status · ui_action · card · text · revise · done · error
History is append-only and verbatim (preserved thinking needs the exact prior
content); per-turn context is appended as a role:"system" message.
"""
from __future__ import annotations

import json
import logging
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import anthropic
from sqlalchemy import func, select, update

from app.agent.grounding import allowed_numbers, ungrounded
from app.agent.prompt import system_prompt, view_context, weights_text
from app.agent.sources import merge as merge_sources
from app.agent.sources import sources_for
from app.agent.tools import REGISTRY, run_tool, schemas
from app.config import get_settings
from app.db import session_scope
from app.models import Conversation, Message, UsageDaily
from app.scoring.methodology import Hazard

log = logging.getLogger("stormiq.agent")
MAX_MODEL_CALLS = 8
MAX_TOKENS = 8000
PARA = "\n\n"
REPAIR_PREFIX = "[StormIQ automatic grounding check — not written by the user]"
TOOL_STATUS = {
    "rank_hubs": ("Ranking hubs…", "מדרג מרכזים…"),
    "get_hub_risk": ("Loading hub risk details…", "טוען פרטי סיכון…"),
    "compare_hubs": ("Comparing hubs…", "משווה מרכזים…"),
    "get_active_alerts": ("Checking active NWS alerts…", "בודק התרעות פעילות…"),
    "explain_methodology": ("Looking up the methodology…", "בודק את המתודולוגיה…"),
    "show_on_dashboard": ("Updating the dashboard…", "מעדכן את הלוח…"),
    "what_if_weights": ("Re-ranking with new weights…", "מדרג מחדש עם משקלים חדשים…"),
    "get_storm_history": ("Pulling the storm record…", "שולף היסטוריית סופות…"),
    "shared_storms": ("Checking storms that hit both hubs…", "בודק סופות משותפות…"),
    "get_weather_history": ("Reading daily weather records…", "קורא נתוני מזג אוויר יומיים…"),
    "get_alert_history": ("Searching the NWS warnings archive…", "מחפש בארכיון האזהרות…"),
}
# Tools whose results are rendered as data cards in the answer. Cards are built
# from the deterministic tool output, never from the model's prose.
CARD_TOOLS = {"rank_hubs", "get_hub_risk", "compare_hubs", "get_active_alerts", "what_if_weights",
              "get_storm_history", "shared_storms", "get_weather_history", "get_alert_history"}


class AgentUnavailable(RuntimeError):
    pass


def _client() -> anthropic.Anthropic:
    settings = get_settings()
    key = settings.anthropic_api_key
    if key is None and settings.environment == "development" and settings.agent_dev_model:
        from app.agent.devmodel import DevClient  # UI development only; see devmodel.py
        return DevClient()  # type: ignore[return-value]
    if key is None:
        raise AgentUnavailable("The AI assistant is not configured (missing ANTHROPIC_API_KEY).")
    return anthropic.Anthropic(api_key=key.get_secret_value(), max_retries=2)


def _today_usage() -> int:
    with session_scope() as s:
        u = s.get(UsageDaily, datetime.now(UTC).date())
        return (u.input_tokens + u.output_tokens) if u else 0


def _record_usage(s: Any, usage: Any) -> None:
    """Add one model call's tokens to today's total (inside the caller's session)."""
    day = datetime.now(UTC).date()
    inp = (usage.input_tokens or 0) + (getattr(usage, "cache_creation_input_tokens", 0) or 0) \
        + (getattr(usage, "cache_read_input_tokens", 0) or 0)
    log.info("model call tokens: input=%s cache_write=%s cache_read=%s output=%s", usage.input_tokens,
             getattr(usage, "cache_creation_input_tokens", 0), getattr(usage, "cache_read_input_tokens", 0),
             usage.output_tokens)
    u = s.get(UsageDaily, day) or UsageDaily(day=day, input_tokens=0, output_tokens=0, tts_chars=0, stt_seconds=0.0)
    u.input_tokens += inp
    u.output_tokens += usage.output_tokens or 0
    s.merge(u)


def _add_usage(usage: Any) -> None:
    if usage is not None:
        with session_scope() as s:
            _record_usage(s, usage)


def _load(conversation_id: str) -> list[Message]:
    with session_scope() as s:
        return list(s.scalars(select(Message).where(Message.conversation_id == conversation_id).order_by(Message.seq)))


def _append(conversation_id: str, role: str, content: Any, meta: dict | None = None) -> None:
    with session_scope() as s:
        seq = (s.scalar(select(func.max(Message.seq)).where(Message.conversation_id == conversation_id)) or 0) + 1
        s.add(Message(conversation_id=conversation_id, seq=seq, role=role, content=content, meta=meta or {}))


class _Transcript:
    """The conversation, loaded once per turn and kept in memory; every message is still written through to the
    database as it happens. Reloading the whole history before each model call cost a database round trip per step
    (about a second each against a distant database)."""

    def __init__(self, conversation_id: str):
        self.cid = conversation_id
        self.items = _load(conversation_id)
        self.seq = self.items[-1].seq if self.items else 0

    def add(self, *entries: tuple[str, Any, dict | None], usage: Any = None) -> None:
        with session_scope() as s:
            for role, content, meta in entries:
                self.seq += 1
                m = Message(conversation_id=self.cid, seq=self.seq, role=role, content=content, meta=meta or {})
                s.add(m)
                self.items.append(m)
            if usage is not None:
                _record_usage(s, usage)

    def update_last_meta(self, extra: dict) -> None:
        last = self.items[-1]
        last.meta = {**last.meta, **extra}
        with session_scope() as s:
            s.execute(update(Message).where(Message.conversation_id == self.cid, Message.seq == last.seq)
                      .values(meta=last.meta))

    def api_messages(self) -> list[dict]:
        return [{"role": m.role, "content": m.content} for m in self.items]


def _dump(blocks: list[Any]) -> list[dict]:
    return [b.model_dump(mode="json", exclude_none=True) for b in blocks]


def _grounding_inputs(history: list[Message]) -> tuple[list[Any], list[str], list[str]]:
    """Tool results, the user's own words, and product facts (system prompt + per-turn view context)."""
    results, users, facts = [], [], [system_prompt()]
    for m in history:
        if m.role == "system" and isinstance(m.content, str):
            facts.append(m.content)
            continue
        if m.role != "user":
            continue
        if isinstance(m.content, str):
            if not m.content.startswith(REPAIR_PREFIX):
                users.append(m.content)
            continue
        for b in m.content:
            if b.get("type") == "tool_result":
                c = b.get("content")
                results.append(c if not isinstance(c, list) else [x.get("text", "") for x in c])
            elif b.get("type") == "text" and not b.get("text", "").startswith(REPAIR_PREFIX):
                users.append(b.get("text", ""))
    return results, users, facts


def run_turn(conversation_id: str | None, user_text: str, *, ui_language: str = "en", units: str = "imperial",
             lens: str | None = None, selected: list[str] | None = None,
             weights: tuple[str, dict[Hazard, float] | None] = ("default", None)) -> Iterator[dict]:
    try:
        client = _client()
    except AgentUnavailable as e:
        yield {"type": "error", "code": "not_configured", "message": str(e)}
        return
    if _today_usage() >= get_settings().daily_token_cap:
        yield {"type": "error", "code": "daily_limit",
               "message": "Today's AI usage limit has been reached. The dashboard remains available."}
        return

    if conversation_id is None:
        with session_scope() as s:
            conv = Conversation(title=user_text[:120])
            s.add(conv)
            s.flush()
            conversation_id = conv.id
    yield {"type": "conversation", "id": conversation_id}

    tr = _Transcript(conversation_id)
    focus = next((m.meta.get("focus", []) for m in reversed(tr.items) if m.role == "assistant" and m.meta.get("focus")), [])
    tr.add(("user", user_text, None), ("system", view_context(ui_language, units, lens, selected or [], focus,
                                                             weights=weights_text(*weights)), None))

    tools = schemas()
    sys_blocks = [{"type": "text", "text": system_prompt(), "cache_control": {"type": "ephemeral"}}]
    settings = get_settings()
    repaired = False
    turn_text: list[str] = []
    used_tools: set[str] = set()
    focus_hubs: list[str] = []
    cards: list[dict] = []
    evidence: list[dict] = []   # every successful data-tool result this turn ("View data")
    turn_sources: list[dict] = []

    for _ in range(MAX_MODEL_CALLS):
        messages = tr.api_messages()
        if turn_text and not "".join(turn_text).endswith(PARA):
            turn_text.append(PARA)
            yield {"type": "text", "delta": PARA}
        started = time.monotonic()
        try:
            with client.messages.stream(model=settings.anthropic_model, max_tokens=MAX_TOKENS, system=sys_blocks,
                                        tools=tools, messages=messages,
                                        output_config={"effort": settings.anthropic_effort},
                                        # Prompt caching (D-42): the system marker covers tools + system; the
                                        # automatic breakpoint follows the conversation tail, so each tool step and
                                        # each follow-up re-reads the history at the cached rate.
                                        cache_control={"type": "ephemeral"}) as stream:
                for event in stream:
                    if event.type == "text":
                        turn_text.append(event.text)
                        yield {"type": "text", "delta": event.text}
                response = stream.get_final_message()
            log.info("model call %.1fs, stop=%s, tools=%s", time.monotonic() - started, response.stop_reason,
                     [b.name for b in response.content if b.type == "tool_use"])
        except anthropic.APIStatusError as e:
            log.warning("anthropic error %s", e.status_code)
            yield {"type": "error", "code": "upstream", "message": "The AI service returned an error. Please retry."}
            return
        except anthropic.APIConnectionError:
            yield {"type": "error", "code": "upstream", "message": "Could not reach the AI service. Please retry."}
            return
        tr.add(("assistant", _dump(response.content), {"stop_reason": response.stop_reason}), usage=response.usage)

        if response.stop_reason == "refusal":
            yield {"type": "error", "code": "refusal", "message": "The assistant declined this request."}
            return
        tool_uses = [b for b in response.content if b.type == "tool_use"]
        if response.stop_reason == "max_tokens" and tool_uses:
            yield {"type": "error", "code": "truncated", "message": "The response was cut off. Please retry."}
            return
        if not tool_uses:
            # ---- final answer: deterministic grounding check, one repair attempt
            answer = "".join(turn_text)  # everything shown this turn, including text streamed beside tool calls
            results, users, facts = _grounding_inputs(tr.items)
            bad = ungrounded(answer, allowed_numbers(results, users, facts))
            if bad and not repaired:
                repaired = True
                tr.add(("user", (f"{REPAIR_PREFIX} These figures in your last answer do not appear in any tool "
                        f"result in this conversation: {', '.join(bad)}. Write the complete answer again for the user, "
                        "using only values returned by tools (call a tool if needed); if a figure is not available, "
                        "say so. Your new answer replaces the previous one on screen: the user never saw this check, "
                        "so don't mention it, the correction, or the removed figures."),
                        {"hidden": True}))
                turn_text = []
                yield {"type": "revise"}
                continue
            srcs = merge_sources(turn_sources)
            tr.update_last_meta({"focus": focus_hubs, "cards": cards, "grounded": not bad, "ungrounded": bad,
                                 "revised": repaired, "tools": sorted(used_tools), "sources": srcs,
                                 "evidence": evidence})
            if srcs or evidence:
                yield {"type": "sources", "sources": srcs, "evidence": evidence}
            yield {"type": "done", "conversation_id": conversation_id, "grounded": not bad, "ungrounded": bad,
                   "revised": repaired, "tools": sorted(used_tools)}
            return

        results = []
        for b in tool_uses:
            label = TOOL_STATUS.get(b.name, ("Working…", "עובד…"))
            yield {"type": "tool_status", "tool": b.name, "label": label[1] if ui_language == "he" else label[0]}
            out, is_error, ui = run_tool(b.name, b.input, weights)
            used_tools.add(b.name)
            if not is_error and isinstance(b.input, dict):
                for key in ("hub_id", "hub_ids"):
                    v = b.input.get(key)
                    focus_hubs += [v] if isinstance(v, str) else list(v or [])
                if b.name == "rank_hubs":
                    focus_hubs += [h["hub_id"] for h in out.get("hubs", [])[:5]]
            if ui:
                yield {"type": "ui_action", **ui}
            if not is_error and b.name != "show_on_dashboard":
                evidence.append({"id": b.id, "tool": b.name, "input": b.input, "data": out})
                turn_sources += sources_for(b.name, b.input, out)
            if not is_error and b.name in CARD_TOOLS:
                card = {"id": b.id, "tool": b.name, "input": b.input, "data": out}
                cards.append(card)
                yield {"type": "card", **card}
            results.append({"type": "tool_result", "tool_use_id": b.id, "content": json.dumps(out, ensure_ascii=False),
                            **({"is_error": True} if is_error else {})})
        focus_hubs = list(dict.fromkeys(focus_hubs))[:8]
        tr.add(("user", results, None))

    yield {"type": "error", "code": "too_many_steps", "message": "The assistant needed too many steps; please rephrase."}


__all__ = ["REGISTRY", "run_turn"]
