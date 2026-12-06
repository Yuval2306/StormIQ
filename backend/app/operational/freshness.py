"""How fresh the live (operational) data is.

The poller updates every hub's status only after a successful NWS fetch, so the newest `updated_at` is the time of
the last successful poll. If NWS (or the worker) is down, the app keeps serving the last known levels and says so.
"""
from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func, select

from app.db import session_scope
from app.models import OperationalStatus

POLL_MINUTES = 10
STALE_AFTER_MINUTES = 30  # three missed polls


def operational_freshness(now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    with session_scope() as s:
        last = s.scalar(select(func.max(OperationalStatus.updated_at)))
    if last is None:
        return {"as_of": None, "age_minutes": None, "stale": True,
                "warning": "No live NWS data has been loaded yet; current levels are unknown."}
    if last.tzinfo is None:  # SQLite returns naive datetimes
        last = last.replace(tzinfo=UTC)
    age = round((now - last).total_seconds() / 60)
    out = {"as_of": last.isoformat(timespec="minutes"), "age_minutes": age, "stale": age > STALE_AFTER_MINUTES}
    if out["stale"]:
        out["warning"] = (f"Live NWS data may be out of date: the last successful update was {age} minutes ago "
                          f"({out['as_of']} UTC; normally every {POLL_MINUTES} minutes). These are the last known "
                          "levels and alerts.")
    return out
