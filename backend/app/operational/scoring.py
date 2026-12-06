"""Operational (next-72h) scoring from NWS alerts — docs/risk-scoring.md §7.
Pure functions; no I/O."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

TIER_90 = {
    "Hurricane Warning", "Storm Surge Warning", "Extreme Wind Warning", "Blizzard Warning", "Ice Storm Warning",
    "Typhoon Warning",
}
TIER_70 = {
    "Hurricane Watch", "Tropical Storm Warning", "Flash Flood Warning", "Flood Warning", "Winter Storm Warning",
    "Excessive Heat Warning", "Extreme Heat Warning", "Extreme Cold Warning", "Storm Surge Watch",
    "High Wind Warning", "Coastal Flood Warning", "Lake Effect Snow Warning",
}
TIER_40 = {
    "Tropical Storm Watch", "Winter Storm Watch", "Flood Watch", "Flash Flood Watch", "Heat Advisory",
    "Wind Chill Advisory", "Cold Weather Advisory", "Winter Weather Advisory", "Flood Advisory",
    "Excessive Heat Watch", "Extreme Heat Watch", "Extreme Cold Watch", "Coastal Flood Advisory",
    "Lake Effect Snow Watch", "Freeze Warning", "Hard Freeze Warning", "Wind Advisory", "High Wind Watch",
}
EVENT_HAZARD = {  # for display / filtering
    "Hurricane": "HUR", "Tropical": "HUR", "Storm Surge": "HUR", "Typhoon": "HUR", "Extreme Wind": "HUR",
    "Flood": "FLD", "Blizzard": "WIN", "Ice Storm": "WIN", "Winter": "WIN", "Snow": "WIN",
    "Heat": "HEAT", "Cold": "COLD", "Wind Chill": "COLD", "Freeze": "COLD",
}

LEVELS = ("normal", "elevated", "high", "critical")
THRESHOLDS = (25.0, 50.0, 75.0)       # elevated, high, critical
DOWN_MARGIN = 5.0                     # hysteresis: must drop this far below a threshold...
DOWN_POLLS = 2                        # ...for this many consecutive polls before stepping down


@dataclass(frozen=True)
class AlertView:
    id: str
    event: str
    certainty: str | None
    onset: datetime | None
    ends: datetime | None
    headline: str | None = None
    description: str | None = None


def base_points(event: str, description: str | None = None) -> float:
    if event == "Flash Flood Warning" and description and "FLASH FLOOD EMERGENCY" in description.upper():
        return 90.0
    if event in TIER_90:
        return 90.0
    if event in TIER_70:
        return 70.0
    if event in TIER_40:
        return 40.0
    return 10.0


def hazard_of(event: str) -> str | None:
    return next((h for k, h in EVENT_HAZARD.items() if k in event), None)


def alert_points(a: AlertView, now: datetime) -> float:
    pts = base_points(a.event, a.description)
    if a.ends and a.ends < now:
        return 0.0
    lead = (a.onset - now) if a.onset else timedelta(0)
    if lead > timedelta(hours=72):
        return 0.0
    timing = 1.0 if lead <= timedelta(hours=24) else 0.8 if lead <= timedelta(hours=48) else 0.6
    certainty = 0.8 if (a.certainty or "").lower() == "possible" else 1.0 if (a.certainty or "").lower() in ("observed", "likely") else 0.9
    return round(pts * timing * certainty, 1)


def hub_score(items: list[tuple[str, float]]) -> float:
    """items = [(event_type, points)]. Repeated alerts of the same event type
    (e.g. several river Flood Warnings in one county) count once, at their max;
    the hub score is the top event plus 10% of the other event types."""
    best: dict[str, float] = {}
    for event, pts in items:
        best[event] = max(best.get(event, 0.0), pts)
    p = sorted(best.values(), reverse=True)
    if not p:
        return 0.0
    return round(min(100.0, p[0] + 0.1 * sum(p[1:])), 1)


def raw_level(score: float) -> int:
    return sum(score >= t for t in THRESHOLDS)


@dataclass(frozen=True)
class LevelDecision:
    level: int
    below_count: int


def next_level(prev_level: int, prev_below: int, score: float) -> LevelDecision:
    """Up immediately; down one step only after DOWN_POLLS consecutive polls
    more than DOWN_MARGIN below the current level's threshold."""
    target = raw_level(score)
    if target >= prev_level:
        return LevelDecision(target, 0)
    threshold = THRESHOLDS[prev_level - 1]
    if score < threshold - DOWN_MARGIN:
        below = prev_below + 1
        if below >= DOWN_POLLS:
            return LevelDecision(max(target, prev_level - 1), 0)
        return LevelDecision(prev_level, below)
    return LevelDecision(prev_level, 0)
