"""Build a readable Markdown log of the development conversation from a Claude Code
session export (the transcript.jsonl inside the zip from the session menu's Export).

Keeps user messages and Claude's text replies; drops tool calls, tool output and
system context. The raw export stays OUT of the repo because it contains account
details — only the generated Markdown is committed.

Usage:  python scripts/conversation_log.py <path/to/export.zip> docs/conversation/conversation-log.md
"""
import json
import re
import sys
import zipfile

COMPACTED = "This session is being continued from a previous conversation that ran out of context."


def clean(text: str) -> str:
    text = re.sub(r"<system-reminder>.*?</system-reminder>", "", text, flags=re.S)
    text = re.sub(r"<local-command-caveat>.*?</local-command-caveat>", "", text, flags=re.S)
    text = re.sub(r"<command-[a-z-]+>.*?</command-[a-z-]+>", "", text, flags=re.S)
    text = re.sub(r"</?local-command-stdout>", "", text)
    text = re.sub(r"<pasted_content[^>]*>|</pasted_content[^>]*>", "", text)
    text = re.sub(r"<artifact-view-context[^>]*>.*?</artifact-view-context>", "", text, flags=re.S)
    text = re.sub(r"<artifact-content-authored-by-others/>", "", text)
    text = re.sub(r"<task-notification>.*?</task-notification>", "", text, flags=re.S)  # background-task events
    text = re.sub(r"<agent-message[^>]*>.*?</agent-message>", "", text, flags=re.S)  # subagent reports
    return text.strip()


def main(export_zip: str, out_path: str) -> None:
    with zipfile.ZipFile(export_zip) as z:
        lines = z.read("transcript.jsonl").decode("utf-8").splitlines()
    rows: list[tuple[str, str, str]] = []
    for line in lines:
        d = json.loads(line)
        if d.get("isSidechain") or d.get("isMeta"):
            continue
        msg = d.get("message") or {}
        if d.get("type") == "user":
            c = msg.get("content")
            if isinstance(c, list):
                c = "\n".join(b.get("text", "") for b in c if b.get("type") == "text")
            txt = clean(c) if isinstance(c, str) else ""
            if COMPACTED in txt[:600]:  # Claude Code's own summary at a context compaction, not the user's words
                rows.append(("Note", d["timestamp"], "_The context window filled up here. Claude Code summarized the "
                                                     "conversation so far and the work continued from that summary._"))
            elif txt:
                rows.append(("User", d["timestamp"], txt))
        elif (d.get("type") == "attachment" and (d.get("attachment") or {}).get("type") == "queued_command"
              and d["attachment"].get("commandMode") == "prompt"):
            # a message the user sent while Claude was working; it reaches Claude mid-turn
            txt = clean(str(d["attachment"].get("prompt") or ""))
            if txt:
                rows.append(("User", d["timestamp"], txt))
        elif d.get("type") == "assistant":
            txt = "\n".join(b.get("text", "") for b in (msg.get("content") or []) if b.get("type") == "text").strip()
            if txt:
                if rows and rows[-1][0] == "Claude":
                    rows[-1] = ("Claude", rows[-1][1], rows[-1][2] + "\n\n" + txt)
                else:
                    rows.append(("Claude", d["timestamp"], txt))
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("# StormIQ — Conversation Log\n\nReadable record of the AI-assisted development session, from planning "
                "to deployment (user messages and Claude's replies; tool calls, tool output and system context "
                "omitted).\n\n")
        for who, ts, txt in rows:
            f.write(f"---\n\n### {who} · {ts[:16].replace('T', ' ')} UTC\n\n{txt}\n\n")
    print(f"wrote {len(rows)} entries to {out_path}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
