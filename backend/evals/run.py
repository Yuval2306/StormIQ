"""Reusable evaluation suite: runs the cases in evals/cases.json through the real agent and checks each turn.

    uv run python -m evals.run                 # every case
    uv run python -m evals.run dashboard_weights_followed default_weights

Uses ANTHROPIC_API_KEY from backend/.env (real model calls, billed). The app runs in-process with the login gate
turned off for this process only. Writes evals/reports/<time>.jsonl (one record per turn) and exits 1 on any failure.
"""
from __future__ import annotations

import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import create_app

HERE = Path(__file__).parent


def run_turn(client: TestClient, body: dict) -> dict:
    rec: dict = {"answer": "", "calls": [], "tools": [], "end": None}
    with client.stream("POST", "/api/chat", json=body) as r:
        if r.status_code != 200:
            return {**rec, "end": {"type": "error", "message": f"HTTP {r.status_code}: {r.read()[:300]!r}"}}
        for line in r.iter_lines():
            if not line.startswith("data:"):
                continue
            e = json.loads(line[5:])
            match e["type"]:
                case "conversation":
                    rec["conversation_id"] = e["id"]
                case "text":
                    rec["answer"] += e["delta"]
                case "revise":
                    rec["answer"] = ""
                case "sources":
                    rec["calls"] = [{"tool": x["tool"], "input": x["input"]} for x in e["evidence"]]
                case "done" | "error":
                    rec["end"] = e
    rec["tools"] = (rec["end"] or {}).get("tools", [])
    return rec


def check(turn: dict, rec: dict) -> list[str]:
    fails: list[str] = []
    end = rec["end"] or {"type": "error", "message": "stream ended without done"}
    if end["type"] == "error":
        return [f"error: {end.get('code', '')} {end.get('message', '')}".strip()]
    used, text = set(rec["tools"]), rec["answer"].lower()
    if turn.get("tools_any") and not used & set(turn["tools_any"]):
        fails.append(f"expected one of {turn['tools_any']}, called {sorted(used)}")
    if bad := used & set(turn.get("tools_none", [])):
        fails.append(f"should not call {sorted(bad)}")
    for tool, want in turn.get("tool_input", {}).items():
        inputs = [c["input"] for c in rec["calls"] if c["tool"] == tool]
        if not any(all(i.get(k) == v for k, v in want.items()) for i in inputs):
            fails.append(f"no {tool} call with {want}; got {inputs or 'no call'}")
    if turn.get("contains_any") and not any(s.lower() in text for s in turn["contains_any"]):
        fails.append(f"answer mentions none of {turn['contains_any']}")
    fails += [f"answer lacks {s!r}" for s in turn.get("contains_all", []) if s.lower() not in text]
    fails += [f"answer mentions {s!r}" for s in turn.get("not_contains", []) if s.lower() in text]
    if turn.get("language") == "he":
        letters = [ch for ch in rec["answer"] if ch.isalpha()]
        if sum(0x0590 <= ord(ch) <= 0x05FF for ch in letters) < 0.5 * max(len(letters), 1):
            fails.append("answer is not mostly Hebrew")
    if turn.get("grounded", True) and not end.get("grounded"):
        fails.append(f"ungrounded numbers {end.get('ungrounded')}")
    return fails


def main(only: set[str]) -> int:
    cases = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))["cases"]
    get_settings().app_password = None  # this process only
    client = TestClient(create_app())
    (HERE / "reports").mkdir(exist_ok=True)
    report = HERE / "reports" / f"{datetime.now(UTC):%Y%m%d-%H%M%S}.jsonl"
    passed = failed = 0
    with report.open("w", encoding="utf-8") as out:
        for case in cases:
            if only and case["id"] not in only:
                continue
            conv = None
            for n, turn in enumerate(case["turns"], 1):
                body = {"message": turn["q"], "conversation_id": conv, "ui_language": case.get("lang", "en"),
                        "units": case.get("units", "imperial"), "weights_preset": case.get("weights_preset", "default"),
                        "custom_weights": case.get("custom_weights")}
                t0 = time.time()
                rec = run_turn(client, body)
                conv = rec.get("conversation_id", conv)
                fails = check(turn, rec)
                passed, failed = passed + (not fails), failed + bool(fails)
                out.write(json.dumps({"case": case["id"], "turn": n, "q": turn["q"], "pass": not fails, "fails": fails,
                                      "secs": round(time.time() - t0, 1), "tools": rec["tools"], "calls": rec["calls"],
                                      "answer": rec["answer"]}, ensure_ascii=False) + "\n")
                print(f"{'PASS' if not fails else 'FAIL'}  {case['id']} #{n}" + "".join(f"\n      - {f}" for f in fails),
                      flush=True)
    print(f"\n{passed} passed, {failed} failed · report: {report}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(set(sys.argv[1:])))
