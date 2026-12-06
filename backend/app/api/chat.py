from __future__ import annotations

import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from app.agent.runner import REPAIR_PREFIX, run_turn
from app.auth import require_session
from app.db import session_scope
from app.models import Conversation, Message

router = APIRouter(prefix="/api", tags=["chat"], dependencies=[Depends(require_session)])


class ChatIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str
    conversation_id: str | None = None
    ui_language: Literal["en", "he"] = "en"
    units: Literal["imperial", "metric"] = "imperial"
    lens: Literal["strategic", "operational"] | None = None
    selected_hubs: list[str] = []


@router.post("/chat")
def chat(body: ChatIn) -> StreamingResponse:
    if not body.message.strip() or len(body.message) > 4000:
        raise HTTPException(422, "message must be 1–4000 characters")

    def sse():
        for ev in run_turn(body.conversation_id, body.message.strip(), ui_language=body.ui_language,
                           units=body.units, lens=body.lens, selected=body.selected_hubs):
            yield f"event: {ev['type']}\ndata: {json.dumps(ev, ensure_ascii=False)}\n\n"

    return StreamingResponse(sse(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/conversations/{conversation_id}")
def conversation(conversation_id: str) -> dict:
    """User-visible transcript: user text + assistant text (no tool/system/thinking blocks)."""
    with session_scope() as s:
        if s.get(Conversation, conversation_id) is None:
            raise HTTPException(404, "conversation not found")
        out = []
        for m in s.scalars(select(Message).where(Message.conversation_id == conversation_id).order_by(Message.seq)):
            if m.role == "user" and isinstance(m.content, str) and not m.content.startswith(REPAIR_PREFIX):
                out.append({"role": "user", "text": m.content})
            elif m.role == "assistant" and isinstance(m.content, list):
                text = "".join(b.get("text", "") for b in m.content if b.get("type") == "text")
                if text and not any(b.get("type") == "tool_use" for b in m.content):
                    out.append({"role": "assistant", "text": text, "grounded": m.meta.get("grounded"),
                                "revised": m.meta.get("revised", False)})
        return {"id": conversation_id, "messages": out}
