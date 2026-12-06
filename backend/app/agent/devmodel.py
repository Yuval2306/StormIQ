"""Development stand-in for the Claude API (no key, no network).

Only used when ENVIRONMENT=development, AGENT_DEV_MODEL=true and no ANTHROPIC_API_KEY is set. It
picks real tools by keyword, then writes a short templated answer from the real tool results, and
streams it with small delays. Its only purpose is to build and test the chat UI (streaming, data
cards, map actions) before the real key is available. It is not the agent and never ships.
"""
from __future__ import annotations

import json
import re
import time
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any

from anthropic.types import Message, TextBlock, ToolUseBlock, Usage

from app.services.strategic import hubs

BANDS_EN = {"very_low": "Very low", "low": "Low", "moderate": "Moderate", "high": "High", "very_high": "Very high"}
HAZ_EN = {"HUR": "hurricane", "FLD": "flood", "WIN": "winter weather", "HEAT": "extreme heat", "COLD": "extreme cold"}


def _msg(content: list, stop: str) -> Message:
    return Message(id=f"msg_dev_{time.time_ns()}", type="message", role="assistant", model="dev-model",
                   content=content, stop_reason=stop, stop_sequence=None,
                   usage=Usage(input_tokens=0, output_tokens=0))


def _tool(name: str, inp: dict) -> ToolUseBlock:
    return ToolUseBlock(type="tool_use", id=f"toolu_dev_{name}_{time.time_ns()}", name=name, input=inp)


def _mentioned(text: str) -> list[str]:
    t = text.lower()
    found = []
    for h in hubs().values():
        names = [h.name_en.lower().split(" /")[0], h.name_he]
        if re.search(rf"\b{h.id.lower()}\b", t) or any(n and n in t for n in names):
            found.append(h.id)
    return found


def _plan(question: str) -> list[ToolUseBlock]:
    q = question.lower()
    ids = _mentioned(question)
    if "what if" in q or "twice" in q or "מה אם" in q:
        haz = "FLD" if "flood" in q or "הצפ" in q else "HEAT" if "heat" in q else "HUR"
        mult = {h: 1 for h in HAZ_EN} | {haz: 2}
        return [_tool("what_if_weights", {"base_preset": "default", "multipliers": mult, "top_n": 8})]
    if any(w in q for w in ("alert", "now", "today", "72", "התרע", "עכשיו")):
        return [_tool("get_active_alerts", {"hub_ids": ids}),
                _tool("show_on_dashboard", {"action": "set_lens", "hub_ids": [], "lens": "operational",
                                            "hazard": "unchanged"})]
    if len(ids) >= 2 and any(w in q for w in ("backup", "both", "same storm", "shared", "גיבוי")):
        return [_tool("shared_storms", {"hub_ids": ids[:6]})]
    if "storm" in q and ids:
        return [_tool("get_storm_history", {"hub_id": ids[0], "from_year": 1950, "to_year": 2025})]
    if len(ids) >= 2:
        ids = ids[:4]
        return [_tool("compare_hubs", {"hub_ids": ids, "lens": "both"}),
                _tool("show_on_dashboard", {"action": "open_compare", "hub_ids": ids, "lens": "strategic",
                                            "hazard": "unchanged"})]
    if len(ids) == 1:
        return [_tool("get_hub_risk", {"hub_id": ids[0], "lens": "both"}),
                _tool("show_on_dashboard", {"action": "open_hub", "hub_ids": ids, "lens": "unchanged",
                                            "hazard": "unchanged"})]
    haz = next((k for k, v in {"HUR": "hurric", "FLD": "flood", "WIN": "snow", "HEAT": "heat", "COLD": "cold"}.items()
                if v in q), "COMPOSITE")
    return [_tool("rank_hubs", {"lens": "strategic", "hazard": haz, "weights_preset": "default", "region": "any",
                                "order": "highest", "top_n": 5}),
            _tool("show_on_dashboard", {"action": "highlight", "hub_ids": [], "lens": "strategic", "hazard": haz})]


def _answer(results: dict[str, dict]) -> str:
    if r := results.get("rank_hubs"):
        rows = r.get("hubs", [])
        if not rows:
            return "No hubs matched that request."
        top = rows[0]
        lines = [(f"**{top['name']}** has the highest {r.get('hazard_name', ['overall'])[0].lower()} exposure, "
                 f"at {top['score']:.1f} ({BANDS_EN.get(top['band'], top['band'])}).")]
        lines += [f"- {x['name']}: {x['score']:.1f}" for x in rows[1:]]
        if top.get("tied_with"):
            lines.append(f"\n{top['name']} is statistically tied with {', '.join(top['tied_with'][:3])}.")
        return "\n".join(lines)
    if r := results.get("compare_hubs"):
        comp = r["strategic"]["COMPOSITE"]
        names = {h["hub_id"]: h["name"] for h in r["hubs"]}
        lo = comp["lowest"]
        text = f"**{names[lo]}** has the lowest long-term exposure of the group, at {comp['scores'][lo]:.1f}."
        if comp["statistically_tied"]:
            text += " The overall scores are within 2.5 points, so treat them as tied."
        peaks = []
        for hid, name in names.items():
            best = max(HAZ_EN, key=lambda k: r["strategic"][k]["scores"][hid] or 0)
            peaks.append(f"- **{name}**: {HAZ_EN[best]} {r['strategic'][best]['scores'][hid]:.1f}")
        return text + "\n\nThe main threat at each site:\n" + "\n".join(peaks)
    if r := results.get("get_hub_risk"):
        s = r["strategic"]
        c = s["composite"]
        text = f"**{s['name']}** scores {c['score']:.1f} overall ({BANDS_EN[c['band']]}), rank {c['rank']} of {c['of']}."
        p = s["peak_hazard"]
        if p["masked_by_composite"]:
            text += f" The overall score hides its {HAZ_EN[p['hazard']]} exposure, which is {p['score']:.1f}."
        op = r.get("operational", {})
        text += f"\n\nRight now the hub is at **{op.get('level', 'normal')}** operational level."
        return text
    if r := results.get("get_active_alerts"):
        if not r["count"]:
            return "There are no active NWS alerts for those hubs right now."
        a = r["alerts"][0]
        return (f"There are {r['count']} active NWS alerts. The most significant is a **{a['event']}** "
                f"affecting {hubs()[a['hub_id']].name_en}.")
    if r := results.get("what_if_weights"):
        m = r["biggest_moves"]
        if not m:
            return "That change doesn't move any hub's rank."
        x = m[0]
        return (f"The biggest move is **{x['name']}**, from rank {x['rank_before']} to {x['rank_after']}. "
                f"**{r['hubs'][0]['name']}** is now first, at {r['hubs'][0]['score_after']:.1f}.")
    if r := results.get("get_storm_history"):
        hur = [x for x in r["storms"] if x["hurricane_force"]]
        text = (f"**{r['name']}** has had {r['hurricane_force_count']} hurricane-force storms within 100 km since "
                f"{r['since_year']}, and {r['ts_force_count']} at tropical-storm force or stronger.")
        if hur:
            text += f" The most recent hurricane-force pass was **{hur[0]['name'].title()}** in {hur[0]['year']}."
        return text
    if r := results.get("shared_storms"):
        p = r["pairs"][0]
        a, b = (next(h["name"] for h in r["hubs"] if h["hub_id"] == x) for x in p["hubs"])
        return (f"**{a}** and **{b}** were both hit by {p['shared_hurricane_force']} of the same hurricane-force "
                f"storms since {r['since_year']}, and {p['shared_ts_force']} at tropical-storm force.")
    return "Done."


class _Stream:
    def __init__(self, msg: Message):
        self.msg = msg

    def __iter__(self):
        for b in self.msg.content:
            if b.type == "text":
                for piece in re.findall(r"\S+\s*|\s+", b.text):
                    time.sleep(0.025)
                    yield SimpleNamespace(type="text", text=piece)

    def get_final_message(self) -> Message:
        return self.msg


class DevClient:
    def __init__(self) -> None:
        self.messages = SimpleNamespace(stream=self._stream)

    @contextmanager
    def _stream(self, **kw: Any):
        msgs = kw["messages"]
        last_user = next(m for m in reversed(msgs) if m["role"] == "user")
        time.sleep(0.5)
        if isinstance(last_user["content"], list) and any(b.get("type") == "tool_result" for b in last_user["content"]):
            assistant = next(m for m in reversed(msgs) if m["role"] == "assistant")
            names = {b["id"]: b["name"] for b in assistant["content"] if b.get("type") == "tool_use"}
            results = {names[b["tool_use_id"]]: json.loads(b["content"]) for b in last_user["content"]
                       if b.get("type") == "tool_result" and not b.get("is_error")}
            yield _Stream(_msg([TextBlock(type="text", text=_answer(results))], "end_turn"))
        else:
            yield _Stream(_msg(_plan(str(last_user["content"])), "tool_use"))
