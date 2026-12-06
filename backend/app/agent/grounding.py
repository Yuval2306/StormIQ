"""Deterministic number-grounding check (docs/agent-reliability.md §3.3).

Every number in the agent's final answer must trace to a tool result in this
conversation, the user's own words, the product's own definitions (the system
prompt, e.g. "next 72 hours", and the per-turn view context, e.g. today's date),
a rank/list position ≤ 40, or the constants 40 and 100. Hebrew text uses the same
digits, so one regex serves both.
"""
from __future__ import annotations

import json
import re
from typing import Any

NUM_RE = re.compile(r"(?<![\w.])[-−]?\d{1,3}(?:,\d{3})+(?:\.\d+)?|(?<![\w.])[-−]?\d+(?:\.\d+)?")
ALWAYS_OK = {40.0, 100.0, 0.0}


def _to_float(tok: str) -> float | None:
    try:
        return abs(float(tok.replace(",", "").replace("−", "-")))
    except ValueError:
        return None


def numbers_in(text: str) -> list[tuple[str, float]]:
    out = []
    for m in NUM_RE.finditer(text):
        v = _to_float(m.group())
        if v is not None:
            out.append((m.group(), v))
    return out


def _walk(obj: Any, acc: set[float]) -> None:
    if isinstance(obj, dict):
        for v in obj.values():
            _walk(v, acc)
    elif isinstance(obj, list):
        for v in obj:
            _walk(v, acc)
    elif isinstance(obj, bool):
        return
    elif isinstance(obj, (int, float)):
        acc.add(abs(float(obj)))
    elif isinstance(obj, str):
        for _, v in numbers_in(obj):
            acc.add(v)


def allowed_numbers(tool_results: list[Any], user_texts: list[str], facts: list[str] | None = None) -> set[float]:
    """facts: product text the model is given as true (system prompt, view context). Numbers there are
    definitions, not data, so stating them is not a grounding failure."""
    base: set[float] = set()
    for t in facts or []:
        _walk(t, base)
    for r in tool_results:
        _walk(r if not isinstance(r, str) else json.loads(r) if r.startswith(("{", "[")) else r, base)
    for t in user_texts:
        _walk(t, base)
    allowed = set(ALWAYS_OK)
    for v in base:
        allowed |= {v, round(v), round(v, 1), float(int(v))}
    return allowed


def ungrounded(answer: str, allowed: set[float]) -> list[str]:
    bad = []
    for tok, v in numbers_in(answer):
        if v in allowed:
            continue
        if v.is_integer() and 1 <= v <= 40:       # ranks, list positions, counts of hubs
            continue
        if any(abs(v - a) <= 0.05 for a in allowed):   # display rounding
            continue
        bad.append(tok)
    return bad
