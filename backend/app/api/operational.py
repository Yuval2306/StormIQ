from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.auth import require_session
from app.db import session_scope
from app.models import HubAlert, Notification, NwsAlert, OperationalStatus
from app.operational.freshness import operational_freshness
from app.operational.scoring import hazard_of

router = APIRouter(prefix="/api", tags=["operational"], dependencies=[Depends(require_session)])


@router.get("/operational")
def operational() -> dict:
    with session_scope() as s:
        status = {st.hub_id: {"level": st.level, "score": st.score, "updated_at": st.updated_at.isoformat(),
                              "alert_ids": st.alert_ids} for st in s.scalars(select(OperationalStatus))}
        rows = s.execute(select(HubAlert, NwsAlert).join(NwsAlert, NwsAlert.id == HubAlert.alert_id)
                         .where(NwsAlert.active.is_(True))).all()
        alerts: dict[str, list] = {}
        for ha, a in sorted(rows, key=lambda x: -x[0].points):
            alerts.setdefault(ha.hub_id, []).append({
                "id": a.id, "event": a.event, "hazard": hazard_of(a.event), "points": ha.points,
                "matched_on": ha.matched_on, "severity": a.severity, "headline": a.headline,
                "onset": a.onset.isoformat() if a.onset else None,
                "ends": (a.ends or a.expires).isoformat() if (a.ends or a.expires) else None})
    updated = max((v["updated_at"] for v in status.values()), default=None)
    fresh = operational_freshness()
    return {"updated_at": updated, "stale": fresh["stale"], "age_minutes": fresh["age_minutes"], "hubs": {h: {**v, "alerts": alerts.get(h, [])} for h, v in status.items()}}


@router.get("/notifications")
def notifications(limit: int = Query(50, ge=1, le=200), unread_only: bool = False) -> dict:
    with session_scope() as s:
        q = select(Notification).order_by(Notification.created_at.desc()).limit(limit)
        if unread_only:
            q = q.where(Notification.read_at.is_(None))
        items = [{"id": n.id, "created_at": n.created_at.isoformat(), "hub_id": n.hub_id, "kind": n.kind,
                  "from_level": n.from_level, "to_level": n.to_level, "direction": n.direction,
                  "alert_ids": n.alert_ids, "detail": n.detail, "read": n.read_at is not None,
                  "emailed": n.emailed_at is not None} for n in s.scalars(q)]
    return {"notifications": items, "unread": sum(not i["read"] for i in items)}


@router.post("/notifications/read", status_code=204)
def mark_read(ids: list[int]) -> None:
    with session_scope() as s:
        for n in s.scalars(select(Notification).where(Notification.id.in_(ids))):
            n.read_at = n.read_at or datetime.now(UTC)
