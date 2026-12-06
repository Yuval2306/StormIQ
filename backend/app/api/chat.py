from __future__ import annotations

import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, field_validator
from sqlalchemy import select

from app.agent.runner import REPAIR_PREFIX, run_turn
from app.auth import require_session
from app.db import session_scope
from app.models import Conversation, Message
from app.scoring.methodology import Hazard
from app.services.strategic import normalize_weights

router = APIRouter(prefix="/api", tags=["chat"], dependencies=[Depends(require_session)])


class ChatIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str
    conversation_id: str | None = None
    ui_language: Literal["en", "he"] = "en"
    units: Literal["imperial", "metric"] = "imperial"
    lens: Literal["strategic", "operational"] | None = None
    selected_hubs: list[str] = []
    # the composite weights selected on the dashboard; the agent uses them unless the user names a preset
    weights_preset: Literal["default", "equal", "asset_protection", "continuity"] = "default"
    custom_weights: dict[Literal["HUR", "FLD", "WIN", "HEAT", "COLD"], float] | None = None

    @field_validator("custom_weights")
    @classmethod
    def _valid_weights(cls, v: dict[str, float] | None) -> dict[str, float] | None:
        if v is not None:
            normalize_weights({Hazard(k): w for k, w in v.items()})  # raises ValueError → 422
        return v

    def weights(self) -> tuple[str, dict[Hazard, float] | None]:
        custom = {Hazard(k): w for k, w in self.custom_weights.items()} if self.custom_weights else None
        return self.weights_preset, custom


@router.post("/chat")
def chat(body: ChatIn) -> StreamingResponse:
    if not body.message.strip() or len(body.message) > 4000:
        raise HTTPException(422, "message must be 1–4000 characters")

    def sse():
        for ev in run_turn(body.conversation_id, body.message.strip(), ui_language=body.ui_language,
                           units=body.units, lens=body.lens, selected=body.selected_hubs,
                           weights=body.weights()):
            yield f"event: {ev['type']}\ndata: {json.dumps(ev, ensure_ascii=False)}\n\n"

    return StreamingResponse(sse(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/conversations/{conversation_id}")
def conversation(conversation_id: str) -> dict:
    """User-visible transcript, one assistant entry per turn, matching what was streamed live:
    all text of the turn (minus any answer superseded by the grounding repair) plus its data cards."""
    with session_scope() as s:
        conv = s.get(Conversation, conversation_id)
        if conv is None:
            raise HTTPException(404, "conversation not found")
        out: list[dict] = []
        parts: list[str] = []
        final_meta: dict = {}

        def flush() -> None:
            if parts or final_meta.get("cards"):
                out.append({"role": "assistant", "text": "\n\n".join(p.strip() for p in parts if p.strip()),
                            "cards": final_meta.get("cards", []), "sources": final_meta.get("sources", []),
                            "evidence": final_meta.get("evidence", []), "grounded": final_meta.get("grounded"),
                            "ungrounded": final_meta.get("ungrounded", []), "revised": final_meta.get("revised", False)})

        for m in s.scalars(select(Message).where(Message.conversation_id == conversation_id).order_by(Message.seq)):
            if m.role == "user" and isinstance(m.content, str):
                if m.content.startswith(REPAIR_PREFIX):
                    parts = []  # the answer before the repair was replaced; it was cleared on screen too
                    continue
                flush()
                parts, final_meta = [], {}
                out.append({"role": "user", "text": m.content})
            elif m.role == "assistant" and isinstance(m.content, list):
                text = "".join(b.get("text", "") for b in m.content if b.get("type") == "text")
                if text:
                    parts.append(text)
                if "cards" in m.meta:
                    final_meta = m.meta
        flush()
        return {"id": conversation_id, "title": conv.title, "messages": out}


@router.get("/conversations")
def conversations(limit: int = 30) -> dict:
    with session_scope() as s:
        rows = s.scalars(select(Conversation).order_by(Conversation.created_at.desc()).limit(min(limit, 100)))
        return {"conversations": [{"id": c.id, "title": c.title, "created_at": c.created_at.isoformat()} for c in rows]}
