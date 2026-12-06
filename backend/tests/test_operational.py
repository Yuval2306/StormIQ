from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select

from app.db import session_scope
from app.models import Notification, OperationalStatus
from app.operational.poller import poll_once
from app.operational.scoring import AlertView, alert_points, hub_score, next_level

NOW = datetime(2026, 12, 6, 12, tzinfo=UTC)


def av(event, onset_h=0, certainty="Likely", ends_h=24, desc=None):
    return AlertView("x", event, certainty, NOW + timedelta(hours=onset_h), NOW + timedelta(hours=ends_h), None, desc)


def test_points_tiers_timing_certainty():
    assert alert_points(av("Hurricane Warning"), NOW) == 90
    assert alert_points(av("Winter Storm Warning", onset_h=30, ends_h=60), NOW) == 56.0   # 70 × 0.8
    assert alert_points(av("Flood Watch", certainty="Possible"), NOW) == 32.0             # 40 × 0.8
    assert alert_points(av("Heat Advisory", onset_h=80, ends_h=100), NOW) == 0            # beyond 72 h
    assert alert_points(av("Flood Warning", ends_h=-1), NOW) == 0                         # already ended
    assert alert_points(av("Flash Flood Warning", desc="...FLASH FLOOD EMERGENCY..."), NOW) == 90


def test_same_event_type_counts_once():
    assert hub_score([("Flood Warning", 70)] * 5) == 70
    assert hub_score([("Flood Warning", 70), ("Wind Advisory", 40)]) == 74


def test_hysteresis():
    assert next_level(0, 0, 80).level == 3                  # straight up to critical
    d = next_level(3, 0, 72)                                # just under 75, within margin → stay
    assert d.level == 3 and d.below_count == 0
    d = next_level(3, 0, 60)                                # clearly below: first poll → stay
    assert d.level == 3 and d.below_count == 1
    d = next_level(3, 1, 60)                                # second poll → step down one level
    assert d.level == 2


def _feature(aid, event, zones, onset, ends):
    return {"id": aid, "properties": {"id": aid, "event": event, "certainty": "Likely", "onset": onset.isoformat(),
                                      "ends": ends.isoformat(), "geocode": {"UGC": zones}, "headline": event}}


def test_poll_creates_notification_on_level_crossing():
    feats = [_feature("urn:test:1", "Hurricane Warning", ["TXZ213"], NOW, NOW + timedelta(hours=36))]
    # the first observation of a hub is a silent baseline (a fresh deploy must not email every active alert)
    with session_scope() as s:
        s.execute(delete(OperationalStatus))
    assert poll_once(feats, NOW - timedelta(minutes=20)) == []
    with session_scope() as s:
        assert s.get(OperationalStatus, "HOU").level == "critical"
        s.execute(delete(OperationalStatus))
    assert poll_once([], NOW - timedelta(minutes=10)) == []  # baseline: everything normal
    created = poll_once(feats, NOW)
    assert any(n.hub_id == "HOU" and n.to_level == "critical" and n.direction == "up" for n in created)
    # same alert next poll → no new notification
    assert not [n for n in poll_once(feats, NOW + timedelta(minutes=10)) if n.hub_id == "HOU"]
    # all clear: hysteresis needs two polls below before stepping down
    assert not [n for n in poll_once([], NOW + timedelta(minutes=20)) if n.hub_id == "HOU"]
    down = [n for n in poll_once([], NOW + timedelta(minutes=30)) if n.hub_id == "HOU"]
    assert down and down[0].direction == "down" and down[0].to_level == "high"
    with session_scope() as s:
        assert s.get(OperationalStatus, "HOU").level == "high"
        assert s.scalar(select(Notification).where(Notification.hub_id == "HOU").limit(1)) is not None
