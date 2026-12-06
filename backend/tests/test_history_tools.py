"""Agent-facing history tools: weather history wrapper, NWS warning history, storm year filter.

The warning archive is faked (no network); weather rows are synthetic."""
from datetime import date, timedelta

import pytest
from sqlalchemy import delete

from app.agent.grounding import allowed_numbers, ungrounded
from app.agent.sources import sources_for
from app.agent.tools import run_tool
from app.db import session_scope
from app.history import alerts as ah
from app.history.weather import upsert
from app.models import DailyObs


def _ev(ph, sig, eid, issue, expire, name, wfo="BOU", ugc="COZ040"):
    return {"url": f"/vtec/?year={issue[:4]}&wfo=K{wfo}&phenomena={ph}&significance={sig}&eventid={eid:04d}",
            "issue": issue, "expire": expire, "eventid": eid, "phenomena": ph, "significance": sig, "wfo": wfo,
            "name": name, "ugc": ugc}


EVENTS = [
    _ev("WS", "W", 3, "2024-01-14T06:00:00Z", "2024-01-16T06:00:00Z", "Winter Storm Warning"),
    _ev("WS", "W", 3, "2024-01-14T06:00:00Z", "2024-01-16T06:00:00Z", "Winter Storm Warning", ugc="COZ039"),  # dup
    _ev("WS", "A", 2, "2024-01-12T18:00:00Z", "2024-01-14T06:00:00Z", "Winter Storm Watch"),
    _ev("WW", "Y", 9, "2024-12-20T10:00:00Z", "2024-12-20T22:00:00Z", "Winter Weather Advisory"),
    _ev("SV", "W", 40, "2024-06-01T22:00:00Z", "2024-06-01T23:00:00Z", "Severe Thunderstorm Warning", ugc="COC031"),
    _ev("SC", "Y", 5, "2024-06-02T10:00:00Z", "2024-06-02T20:00:00Z", "Small Craft Advisory"),  # marine
    _ev("WS", "W", 1, "2023-02-01T06:00:00Z", "2023-02-02T06:00:00Z", "Winter Storm Warning"),
]


@pytest.fixture
def archive(monkeypatch):
    monkeypatch.setattr(ah, "events_at", lambda hub_id: EVENTS)


def test_alert_history_counts_dedup_and_filters(archive):
    r, err, _ = run_tool("get_alert_history", {"hub_id": "DEN", "start_date": "2024-01-01", "end_date": "2024-12-31",
                                               "hazard_group": "winter", "level": "warnings_and_watches",
                                               "group_by": "month"})
    assert not err
    assert r["total_products"] == 2  # the zone duplicate counted once; the advisory excluded at this level
    assert {t["type"]: t["count"] for t in r["by_type"]} == {"Winter Storm Warning": 1, "Winter Storm Watch": 1}
    # Jan 13 (local) … Jan 15 (local) → days in effect counted in Mountain time
    assert r["days_with_any_in_effect"] == 4
    assert [p["period"] for p in r["by_period"]] == ["2024-01"]
    assert all(e["link"].startswith("https://mesonet.agron.iastate.edu/vtec/") for e in r["events"])
    every = run_tool("get_alert_history", {"hub_id": "DEN", "start_date": "2024-01-01", "end_date": "2024-12-31",
                                           "hazard_group": "all", "level": "all", "group_by": "season"})[0]
    assert every["total_products"] == 4 and "Small Craft Advisory" not in {t["type"] for t in every["by_type"]}
    assert [p["period"] for p in every["by_period"]] == ["Winter 2023–24", "Summer 2024", "Winter 2024–25"]
    src = sources_for("get_alert_history", {}, r)
    assert src[0]["records"] and src[0]["period"] == "2024-01-01 to 2024-12-31"


def test_alert_history_bad_input_is_a_tool_error(archive):
    base = {"hub_id": "DEN", "hazard_group": "all", "level": "warnings", "group_by": "year"}
    _, err, _ = run_tool("get_alert_history", {**base, "start_date": "2024-13-01", "end_date": "2024-12-31"})
    assert err
    r, err, _ = run_tool("get_alert_history", {**base, "start_date": "1990-01-01", "end_date": "2005-06-30"})
    assert not err and any("archive starts" in n for n in r["coverage"]["notes"])


def test_archive_outage_is_reported_not_raised(monkeypatch):
    def down(hub_id):
        raise ah.ArchiveUnavailable("The NWS alert archive is not responding right now.")
    monkeypatch.setattr(ah, "events_at", down)
    r, err, _ = run_tool("get_alert_history", {"hub_id": "MIA", "start_date": "2024-01-01", "end_date": "2024-12-31",
                                               "hazard_group": "tropical", "level": "warnings", "group_by": "year"})
    assert err and "not responding" in r["error"]


@pytest.mark.parametrize("hub,years", [("TPA", (2004, 2024)), ("MIA", (1950, 1979)), ("CHS", (2016, 2025)),
                                       ("BOS", (1950, 2025))])
def test_storm_year_filter(hub, years):
    full, err, _ = run_tool("get_storm_history", {"hub_id": hub, "from_year": 1950, "to_year": 2025})
    assert not err and "full_record_counts" not in full
    r, err, _ = run_tool("get_storm_history", {"hub_id": hub, "from_year": years[0], "to_year": years[1]})
    assert not err
    assert all(years[0] <= s["year"] <= years[1] for s in r["storms"])
    assert r["ts_force_count"] == len(r["storms"]) <= full["ts_force_count"]
    assert r["hurricane_force_count"] == sum(s["hurricane_force"] for s in r["storms"])
    if years != (1950, 2025):
        assert r["full_record_counts"]["ts_force_count"] == full["ts_force_count"]
    _, err, _ = run_tool("get_storm_history", {"hub_id": hub, "from_year": 2030, "to_year": 2040})
    assert err


@pytest.fixture
def den_rows():
    with session_scope() as s:
        s.execute(delete(DailyObs))
    start = date(2025, 1, 1)
    rows = [{"station_id": "USW00023062", "obs_date": start + timedelta(days=i), "tmax_f": 50.0 + (i % 40),
             "tmin_f": 20.0 + (i % 30), "prcp_in": 0.1 if i % 9 == 0 else 0.0, "snow_in": 1.0 if i % 11 == 0 else 0.0,
             "snwd_in": 0.0, "prcp_trace": False, "snow_trace": i % 13 == 0} for i in range(365)]
    upsert(rows)
    yield
    with session_scope() as s:
        s.execute(delete(DailyObs))


def test_weather_history_tool_end_to_end(den_rows):
    r, err, _ = run_tool("get_weather_history", {
        "hub_id": "DEN", "start_date": "2025-01-01", "end_date": "2025-12-31",
        "conditions": [{"element": "SNOW", "op": "ge", "threshold": 0.1}], "group_by": "none",
        "compare_to_normal": False})
    assert not err, r
    c = r["periods"][0]["conditions"][0]
    assert c["days_met"] == 34 and c["days_with_data"] == 365 and c["pct_of_days_with_data"] == 9.3
    assert r["periods"][0]["metric_display"]["total_snow_in"] == "86.4 cm"
    # every figure the answer would quote is allowed by the checker
    allowed = allowed_numbers([__import__("json").dumps(r)], [])
    assert ungrounded("34 of 365 days (9.3%) had measurable snow, 34 in (86.4 cm) in total.", allowed) == []
    src = sources_for("get_weather_history", {}, r)
    assert src[0]["records"] and src[0]["records"][0]["url"].startswith("https://www.ncei.noaa.gov/")


def test_weather_history_errors_are_tool_errors():
    base = {"hub_id": "DEN", "conditions": [], "group_by": "none", "compare_to_normal": False}
    _, err, _ = run_tool("get_weather_history", {**base, "start_date": "1980-01-01", "end_date": "1980-12-31"})
    assert err
    _, err, _ = run_tool("get_weather_history", {**base, "start_date": "2025-02-30", "end_date": "2025-03-01"})
    assert err


def test_view_context_has_today():
    from app.agent.prompt import view_context
    assert "today=2026-01-05" in view_context("en", "imperial", None, [], [], date(2026, 1, 5))
