"""Poll NWS active alerts for every hub zone, store them, recompute operational
levels with hysteresis, and create notifications on level crossings.

Run once:     uv run python -m app.operational.poller
Run forever:  uv run python -m app.worker   (scheduled in production: see app/worker.py)
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime

import httpx
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import session_scope
from app.models import HubAlert, Notification, NwsAlert, OperationalHistory, OperationalStatus
from app.operational.scoring import LEVELS, AlertView, alert_points, hub_score, next_level
from app.services.strategic import hubs

log = logging.getLogger("stormiq.poller")
NWS = "https://api.weather.gov/alerts/active"


def _dt(v: str | None) -> datetime | None:
    return datetime.fromisoformat(v) if v else None


def fetch_alerts(zones: list[str], client: httpx.Client | None = None) -> list[dict]:
    """Active actual alerts for the given UGC zones (NWS accepts a comma list)."""
    own = client is None
    client = client or httpx.Client(timeout=30, headers={"User-Agent": get_settings().nws_user_agent,
                                                          "Accept": "application/geo+json"})
    try:
        feats: list[dict] = []
        for i in range(0, len(zones), 50):
            r = client.get(NWS, params={"zone": ",".join(zones[i:i + 50]), "status": "actual"})
            r.raise_for_status()
            feats += r.json().get("features", [])
        return feats
    finally:
        if own:
            client.close()


def ingest(s: Session, features: list[dict], now: datetime) -> dict[str, list[tuple[str, str, float, str]]]:
    """Upsert alerts; return {hub_id: [(alert_id, event, points, matched_on)]}."""
    hub_by_zone: dict[str, list[tuple[str, str]]] = {}
    for h in hubs().values():
        for z, kind in ((h.nws_zone, "zone"), (h.nws_county, "county")):
            if z:
                hub_by_zone.setdefault(z, []).append((h.id, kind))
    seen: set[str] = set()
    per_hub: dict[str, list[tuple[str, str, float, str]]] = {}
    for f in features:
        p = f.get("properties", {})
        aid = p.get("id") or f.get("id")
        if not aid or aid in seen:
            continue
        seen.add(aid)
        zones = (p.get("geocode") or {}).get("UGC") or []
        a = s.get(NwsAlert, aid) or NwsAlert(id=aid, first_seen=now)
        a.event, a.severity, a.certainty, a.urgency = p.get("event", ""), p.get("severity"), p.get("certainty"), p.get("urgency")
        a.sent, a.onset = _dt(p.get("sent")), _dt(p.get("onset") or p.get("effective"))
        a.ends, a.expires = _dt(p.get("ends")), _dt(p.get("expires"))
        a.headline, a.description, a.instruction = p.get("headline"), p.get("description"), p.get("instruction")
        a.area_desc, a.zones, a.last_seen, a.active = p.get("areaDesc"), zones, now, True
        s.merge(a)
        view = AlertView(aid, a.event, a.certainty, a.onset, a.ends or a.expires, a.headline, a.description)
        pts = alert_points(view, now)
        matches: dict[str, str] = {}
        for z in zones:
            for hub_id, kind in hub_by_zone.get(z, []):
                if matches.get(hub_id) != "zone":  # a forecast-zone match is more local than county-wide
                    matches[hub_id] = kind
        for hub_id, kind in matches.items():
            per_hub.setdefault(hub_id, []).append((aid, a.event, pts, kind))
    stale = update(NwsAlert).where(NwsAlert.active.is_(True))
    s.execute((stale.where(NwsAlert.id.not_in(seen)) if seen else stale).values(active=False))
    return per_hub


def recompute(s: Session, per_hub: dict[str, list[tuple[str, str, float, str]]], now: datetime) -> list[Notification]:
    s.execute(delete(HubAlert))
    created: list[Notification] = []
    for hub_id in hubs():
        items = per_hub.get(hub_id, [])
        for aid, _event, pts, kind in items:
            s.add(HubAlert(hub_id=hub_id, alert_id=aid, points=pts, matched_on=kind))
        score = hub_score([(ev, p) for _, ev, p, _ in items])
        st = s.get(OperationalStatus, hub_id)
        prev = LEVELS.index(st.level) if st else 0
        d = next_level(prev, st.below_count if st else 0, score)
        alert_ids = [aid for aid, _, p, _ in sorted(items, key=lambda x: -x[2]) if p > 0]
        # First time we see this hub (fresh database or new hub): record the level as a baseline.
        # Notifying would report "Normal -> High" for something that didn't just change, and a new
        # deploy would email one message per hub already under alerts.
        baseline = st is None
        if st is None:
            st = OperationalStatus(hub_id=hub_id)
            s.add(st)
        st.level, st.score, st.below_count, st.alert_ids, st.updated_at = LEVELS[d.level], score, d.below_count, alert_ids, now
        s.add(OperationalHistory(hub_id=hub_id, at=now, level=LEVELS[d.level], score=score))
        if d.level != prev and not baseline:
            n = Notification(hub_id=hub_id, kind="operational_level", from_level=LEVELS[prev], to_level=LEVELS[d.level],
                             direction="up" if d.level > prev else "down", alert_ids=alert_ids[:5],
                             detail={"score": score}, created_at=now)
            s.add(n)
            created.append(n)
    return created


def poll_once(features: list[dict] | None = None, now: datetime | None = None) -> list[Notification]:
    now = now or datetime.now(UTC)
    if features is None:
        zones = sorted({z for h in hubs().values() for z in (h.nws_zone, h.nws_county) if z})
        features = fetch_alerts(zones)
    with session_scope() as s:
        per_hub = ingest(s, features, now)
        s.flush()
        created = recompute(s, per_hub, now)
    log.info("polled %d alerts; %d hubs affected; %d notifications", len(features), len(per_hub), len(created))
    return created


def current_status() -> list[OperationalStatus]:
    with session_scope() as s:
        return list(s.scalars(select(OperationalStatus)))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    for n in poll_once():
        print(n.hub_id, n.from_level, "->", n.to_level)
