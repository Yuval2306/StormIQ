"""Long-term (strategic) risk-change alerts.

After the strategic inputs are refreshed, each hub's bands (composite under the default weights, and every hazard)
are compared with the last recorded run. A band that moved creates a `strategic_band` notification, shown in the
app and emailed like operational level changes. The first run is a silent baseline, and a methodology version
change starts a new baseline (its band moves come from the method, not the weather; see the revision log).

Run once:  uv run python -m app.strategic_alerts
The worker runs it once per UTC day.
"""
from __future__ import annotations

import logging
from datetime import UTC, date, datetime

from sqlalchemy import select

from app.db import session_scope
from app.models import Notification, StrategicRun
from app.scoring.methodology import METHODOLOGY_VERSION, Hazard
from app.services.strategic import clear_caches, strategic_view

log = logging.getLogger("stormiq.strategic_alerts")
BAND_ORDER = ["very_low", "low", "moderate", "high", "very_high"]


def _snapshot() -> tuple[dict[str, dict[str, str | None]], dict[str, dict[str, float | None]], date]:
    view = strategic_view("default")
    bands, scores = {}, {}
    for hid, r in view.results.items():
        bands[hid] = {"COMPOSITE": r.composite_band, **{h.value: r.hazards[h].band for h in Hazard}}
        scores[hid] = {"COMPOSITE": r.composite, **{h.value: r.hazards[h].score for h in Hazard}}
    return bands, scores, view.data_as_of


def check_band_changes(now: datetime | None = None) -> list[Notification]:
    """Record a run and notify on every band that moved since the previous run with the same methodology."""
    now = now or datetime.now(UTC)
    clear_caches()  # pick up freshly loaded inputs
    bands, scores, as_of = _snapshot()
    created: list[Notification] = []
    with session_scope() as s:
        prev = s.scalars(select(StrategicRun).order_by(StrategicRun.id.desc()).limit(1)).first()
        same_inputs = prev is not None and prev.data_as_of == as_of and prev.methodology_version == METHODOLOGY_VERSION
        if same_inputs:
            return []  # nothing new to compare
        if prev is not None and prev.methodology_version == METHODOLOGY_VERSION:
            for hid, now_b in bands.items():
                before = (prev.bands or {}).get(hid, {})
                for key, b in now_b.items():
                    a = before.get(key)
                    if not a or not b or a == b:
                        continue
                    up = BAND_ORDER.index(b) > BAND_ORDER.index(a)
                    n = Notification(hub_id=hid, kind="strategic_band", from_level=a, to_level=b,
                                     direction="up" if up else "down", alert_ids=[], created_at=now,
                                     detail={"hazard": key, "score": scores[hid][key],
                                             "data_as_of": as_of.isoformat(),
                                             "previous_data_as_of": prev.data_as_of.isoformat()})
                    s.add(n)
                    created.append(n)
        elif prev is not None:
            log.info("methodology %s → %s: new strategic baseline, no notifications",
                     prev.methodology_version, METHODOLOGY_VERSION)
        s.add(StrategicRun(created_at=now, methodology_version=METHODOLOGY_VERSION, data_as_of=as_of, bands=bands))
    log.info("strategic run for data as of %s: %d band changes", as_of, len(created))
    return created


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    for n in check_band_changes():
        print(n.hub_id, n.detail.get("hazard"), n.from_level, "->", n.to_level)
