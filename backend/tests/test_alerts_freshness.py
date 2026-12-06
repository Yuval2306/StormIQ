"""Long-term band-change alerts and live-data freshness."""
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import delete, select

from app import strategic_alerts
from app.db import session_scope
from app.models import Notification, OperationalStatus, StrategicRun
from app.notify import render
from app.operational.freshness import operational_freshness
from app.scoring.methodology import METHODOLOGY_VERSION

NOW = datetime(2026, 12, 6, 12, tzinfo=UTC)


@pytest.fixture
def snapshot(monkeypatch):
    state = {"bands": {"HOU": {"COMPOSITE": "high", "HUR": "very_high"}},
             "scores": {"HOU": {"COMPOSITE": 70.0, "HUR": 95.0}}, "as_of": date(2026, 1, 1)}
    monkeypatch.setattr(strategic_alerts, "clear_caches", lambda: None)
    monkeypatch.setattr(strategic_alerts, "_snapshot", lambda: (state["bands"], state["scores"], state["as_of"]))
    with session_scope() as s:
        s.execute(delete(StrategicRun))
        s.execute(delete(Notification).where(Notification.kind == "strategic_band"))
    return state


def test_band_change_flow(snapshot):
    assert strategic_alerts.check_band_changes(NOW) == []                 # first run: silent baseline
    assert strategic_alerts.check_band_changes(NOW) == []                 # same data: nothing new
    snapshot["as_of"] = date(2026, 2, 1)
    snapshot["bands"] = {"HOU": {"COMPOSITE": "very_high", "HUR": "very_high"}}
    snapshot["scores"] = {"HOU": {"COMPOSITE": 81.0, "HUR": 95.0}}
    (n,) = strategic_alerts.check_band_changes(NOW)                       # only the band that moved
    assert (n.hub_id, n.from_level, n.to_level, n.direction) == ("HOU", "high", "very_high", "up")
    assert n.detail["hazard"] == "COMPOSITE" and n.detail["previous_data_as_of"] == "2026-01-01"
    subject, text = render(n)
    assert "long-term Overall risk Very high" in subject and "High to Very high" in text


def test_methodology_change_is_a_new_baseline(snapshot):
    with session_scope() as s:
        s.add(StrategicRun(created_at=NOW, methodology_version="0.0-old", data_as_of=date(2025, 1, 1),
                           bands={"HOU": {"COMPOSITE": "low", "HUR": "low"}}))
    assert strategic_alerts.check_band_changes(NOW) == []
    with session_scope() as s:
        last = s.scalars(select(StrategicRun).order_by(StrategicRun.id.desc()).limit(1)).first()
        assert last.methodology_version == METHODOLOGY_VERSION


def test_freshness_flags_stale_live_data():
    with session_scope() as s:
        s.execute(delete(OperationalStatus))
    assert operational_freshness(NOW)["stale"] is True                    # nothing polled yet
    with session_scope() as s:
        s.add(OperationalStatus(hub_id="HOU", level="normal", score=0.0, alert_ids=[], below_count=0,
                                updated_at=NOW - timedelta(minutes=12)))
    fresh = operational_freshness(NOW)
    assert fresh["age_minutes"] == 12 and fresh["stale"] is False and "warning" not in fresh
    stale = operational_freshness(NOW + timedelta(hours=1))
    assert stale["stale"] is True and "72 minutes ago" in stale["warning"]
    with session_scope() as s:
        s.execute(delete(OperationalStatus))
