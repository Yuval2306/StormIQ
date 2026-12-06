"""Storm-level hurricane history (informational; does not feed any score)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from app.auth import require_session
from app.storms import StormDataError, UnknownHubError, shared_storms, storm_history, storm_tracks

router = APIRouter(prefix="/api/storms", tags=["storms"], dependencies=[Depends(require_session)])


@router.get("/shared")  # declared before /{hub_id} so "shared" is not taken as a hub id
def shared(hubs: str = Query(..., description="2-6 comma-separated hub ids, e.g. JAX,SAV")) -> dict:
    try:
        return shared_storms([h for h in hubs.split(",") if h.strip()])
    except UnknownHubError as e:
        raise HTTPException(404, str(e)) from e
    except StormDataError as e:
        raise HTTPException(422, str(e)) from e


@router.get("/{hub_id}")
def one_hub(hub_id: str) -> dict:
    try:
        return {"history": storm_history(hub_id), "tracks": storm_tracks(hub_id)}
    except UnknownHubError as e:
        raise HTTPException(404, str(e)) from e
