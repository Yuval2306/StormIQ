from datetime import date, timedelta

import pytest
from sqlalchemy import delete, select

from app.db import session_scope
from app.history import weather as wh
from app.history.weather import Condition, WeatherHistoryError, weather_history
from app.models import DailyObs

DEN = "USW00023062"  # Denver uses one station for temperature, snowfall and precipitation
SNOW01 = Condition("SNOW", "ge", 0.1, "measurable snowfall")


@pytest.fixture(autouse=True)
def _clean():
    with session_scope() as s:
        s.execute(delete(DailyObs))
    yield
    with session_scope() as s:
        s.execute(delete(DailyObs))


def row(d: date, station: str = DEN, **kw) -> dict:
    base = {"station_id": station, "obs_date": d, "tmax_f": None, "tmin_f": None, "prcp_in": None, "snow_in": None,
            "snwd_in": None, "prcp_trace": False, "snow_trace": False}
    return base | kw


def full(d: date, snow: float = 0.0, snow_trace: bool = False, prcp: float = 0.0, tmax: float = 40, tmin: float = 20):
    return row(d, snow_in=snow, snow_trace=snow_trace, prcp_in=prcp, tmax_f=tmax, tmin_f=tmin, snwd_in=0.0)


def days(start: date, n: int) -> list[date]:
    return [start + timedelta(days=i) for i in range(n)]


def test_parse_rows_flags():
    recs = [
        {"DATE": "2025-01-01", "STATION": DEN, "SNOW": "0.0", "SNOW_ATTRIBUTES": "T,,7,", "PRCP": "0.00",
         "PRCP_ATTRIBUTES": "T,,7,", "TMAX": "30", "TMAX_ATTRIBUTES": ",,7"},
        {"DATE": "2025-01-02", "STATION": DEN, "SNOW": "0.0", "SNOW_ATTRIBUTES": "P,,7,", "TMAX": "99",
         "TMAX_ATTRIBUTES": ",S,7", "TMIN": "10", "TMIN_ATTRIBUTES": ",,7"},
        {"DATE": "2025-01-03", "STATION": DEN, "TMAX": "", "TMAX_ATTRIBUTES": ""},
    ]
    rows = wh.parse_rows(recs)
    assert len(rows) == 2  # the empty record is dropped
    a, b = rows
    assert a["snow_in"] == 0 and a["snow_trace"] and a["prcp_trace"] and a["tmax_f"] == 30
    assert b["snow_in"] is None          # 'P' = missing, presumed zero → missing
    assert b["tmax_f"] is None           # failed quality control
    assert b["tmin_f"] == 10 and not b["snow_trace"]


def test_upsert_is_idempotent_and_updates():
    wh.upsert([full(date(2025, 1, 1), snow=1.0)])
    wh.upsert([full(date(2025, 1, 1), snow=2.5)])
    with session_scope() as s:
        rows = list(s.scalars(select(DailyObs)))
    assert len(rows) == 1 and rows[0].snow_in == 2.5


def test_conditions_trace_and_aggregates():
    snow = [0, 0, 0.1, 0.5, 2.0, 0, 0, 0.05, 1.2, 0]
    trace = [False, True, False, False, False, False, True, False, False, False]
    ds = days(date(2023, 1, 1), 10)
    wh.upsert([full(d, snow=s, snow_trace=t, prcp=s / 10, tmax=30 + i, tmin=10 - i)
               for i, (d, s, t) in enumerate(zip(ds, snow, trace, strict=True))])
    out = weather_history("DEN", ds[0], ds[-1], [SNOW01, Condition("TMAX", "ge", 35)])
    p = out["periods"][0]
    c = p["conditions"][0]
    assert (c["days_met"], c["days_with_data"], c["trace_only_days"], c["pct_of_days_with_data"]) == (4, 10, 2, 40.0)
    hot = p["conditions"][1]
    assert hot["days_met"] == 5 and "trace_only_days" not in hot  # 35..39
    a = p["aggregates"]
    assert a["total_snow_in"] == round(sum(snow), 1)
    assert a["max_1day_snow_in"] == {"value": 2.0, "date": "2023-01-05"}
    assert a["max_tmax_f"] == {"value": 39.0, "date": "2023-01-10"}
    assert a["min_tmin_f"] == {"value": 1.0, "date": "2023-01-10"}
    assert a["mean_tmax_f"] == 34.5
    assert out["data_through"] == "2023-01-10" and not out["end_clamped"]
    assert out["sources"][0]["url"].endswith(f"GHCND:{DEN}/detail")
    assert all("coverage_warning" not in v for v in p["coverage"].values())


def test_coverage_warning_and_insufficient():
    ds = days(date(2023, 3, 1), 10)
    wh.upsert([full(d, snow=1.0) for d in ds[:8]])            # 80% → warning
    wh.upsert([row(d, tmax_f=50) for d in ds[8:]])             # data runs to the window end, snow missing
    p = weather_history("DEN", ds[0], ds[-1], [SNOW01])["periods"][0]
    assert p["coverage"]["SNOW"]["coverage_warning"] and p["conditions"][0]["pct_of_days_with_data"] == 100.0
    assert "caveat" in p
    with session_scope() as s:
        s.execute(delete(DailyObs).where(DailyObs.obs_date > ds[3]))  # 40% → insufficient
    wh.upsert([row(ds[-1], tmax_f=50)])                         # keep data_through at the window end
    p = weather_history("DEN", ds[0], ds[-1], [SNOW01])["periods"][0]
    assert p["coverage"]["SNOW"]["insufficient"]
    assert p["conditions"][0]["pct_of_days_with_data"] is None
    assert p["aggregates"]["total_snow_in"] is None


def test_grouping_across_year_end():
    s, e = date(2022, 12, 15), date(2023, 1, 15)
    assert [(lbl, a.isoformat(), b.isoformat()) for lbl, a, b in wh._periods(s, e, "year")] == [
        ("2022", "2022-12-15", "2022-12-31"), ("2023", "2023-01-01", "2023-01-15")]
    assert [p[0] for p in wh._periods(s, e, "month")] == ["2022-12", "2023-01"]
    assert [p[0] for p in wh._periods(s, e, "winter_season")] == ["2022–23"]
    assert [p[0] for p in wh._periods(date(2023, 6, 1), date(2023, 8, 31), "winter_season")] == ["2022–23", "2023–24"]
    wh.upsert([full(d, snow=0.2) for d in days(s, 32)])
    out = weather_history("DEN", s, e, [SNOW01], group_by="month")
    assert [(p["label"], p["calendar_days"], p["conditions"][0]["days_met"]) for p in out["periods"]] == [
        ("2022-12", 17, 17), ("2023-01", 15, 15)]


def test_leap_day_windows():
    assert wh._shift(date(2024, 2, 29), -1) == date(2023, 2, 28)
    wins = wh._reference_windows(date(2024, 2, 29), date(2024, 3, 1))
    assert len(wins) == 30
    assert {y: (a, b) for y, a, b in wins}[1997] == (date(1997, 2, 28), date(1997, 3, 1))
    # a window crossing the year end can't use 2024 as a reference year (it would end in 2025)
    assert [y for y, _, _ in wh._reference_windows(date(2025, 12, 20), date(2026, 1, 10))][-1] == 2023


def test_normals_and_rounding_consistency():
    rows = []
    for y in range(1995, 2025):
        ds = days(date(y, 1, 1), 10)
        k = 2 if y % 2 == 0 else 4
        if y == 2001:   # only half the days observed → excluded from the normal
            ds = ds[:5]
        rows += [full(d, snow=0.5 if i < k else 0.0, prcp=0.1) for i, d in enumerate(ds)]
    ds = days(date(2025, 1, 1), 10)
    rows += [full(d, snow=0.5 if i < 5 else 0.0, prcp=0.1) for i, d in enumerate(ds)]
    wh.upsert(rows)
    out = weather_history("DEN", ds[0], ds[-1], [SNOW01], compare_to_normal=True)
    c = out["periods"][0]["conditions"][0]
    years = [y for y in range(1995, 2025) if y != 2001]
    avg = sum(2 if y % 2 == 0 else 4 for y in years) / len(years)
    assert c["normal"] == {"days_met_avg": round(avg, 1), "pct_avg": round(avg * 10, 1), "years_used": 29}
    # shown numbers add up: differences come from the rounded values that are displayed
    assert c["vs_normal"]["days_met"] == round(c["days_met"] - c["normal"]["days_met_avg"], 1)
    assert c["vs_normal"]["pct_points"] == round(c["pct_of_days_with_data"] - c["normal"]["pct_avg"], 1)
    n = out["periods"][0]["normals"]["total_snow_in"]
    assert n["vs_normal"] == round(out["periods"][0]["aggregates"]["total_snow_in"] - n["avg"], 1)
    assert out["sources"][0]["reference_period"] == "1995–2024"


def test_end_is_clamped_to_available_data():
    wh.upsert([full(d) for d in days(date(2025, 1, 1), 10)])
    out = weather_history("DEN", date(2025, 1, 1), date(2025, 12, 31), [SNOW01])
    assert out["end_clamped"] and out["end"] == "2025-01-10" and out["requested_end"] == "2025-12-31"
    assert any("shortened" in c for c in out["caveats"])


def test_errors():
    wh.upsert([full(d) for d in days(date(2025, 1, 1), 3)])
    for args in [("ZZZ", date(2025, 1, 1), date(2025, 1, 2)),          # unknown hub
                 ("DEN", date(2025, 1, 3), date(2025, 1, 1)),          # start after end
                 ("DEN", date(1990, 1, 1), date(2025, 1, 1)),          # before the archive
                 ("DEN", date(2025, 6, 1), date(2025, 6, 30))]:        # after the data
        with pytest.raises(WeatherHistoryError):
            weather_history(*args)
    with pytest.raises(WeatherHistoryError, match="coarser grouping"):
        weather_history("DEN", date(1995, 1, 1), date(2025, 1, 3), group_by="month")
    with pytest.raises(WeatherHistoryError):
        Condition("WIND", "ge", 30)


def test_hub_without_snow_station_reports_unavailable():
    st = wh.stations_for("MIA")
    assert st["snow"] is None and st["temp"]
    wh.upsert([row(d, station=st["temp"]["id"], tmax_f=88, tmin_f=75) for d in days(date(2025, 7, 1), 5)])
    out = weather_history("MIA", date(2025, 7, 1), date(2025, 7, 5), [SNOW01, Condition("TMAX", "ge", 85)])
    p = out["periods"][0]
    assert p["conditions"][0] == {**p["conditions"][0], "available": False}
    assert "days_met" not in p["conditions"][0]
    assert p["conditions"][1]["days_met"] == 5
    assert any("snowfall is not available" in c.lower() for c in out["caveats"])
    assert p["aggregates"]["total_snow_in"] is None


def test_roles_on_different_stations_and_stale_station():
    st = wh.stations_for("ATL")
    temp, snow = st["temp"]["id"], st["snow"]["id"]
    assert temp != snow
    ds = days(date(2025, 1, 1), 30)
    wh.upsert([row(d, station=temp, tmax_f=50, tmin_f=30, prcp_in=0.2) for d in ds])
    wh.upsert([row(d, station=snow, snow_in=1.0, snwd_in=1.0) for d in ds[:10]])   # snow station stops early
    out = weather_history("ATL", ds[0], ds[-1], [SNOW01, Condition("PRCP", "ge", 0.1)])
    p = out["periods"][0]
    assert out["data_through"] == ds[-1].isoformat() and not out["end_clamped"]
    assert p["conditions"][0]["days_met"] == 10 and p["coverage"]["SNOW"]["insufficient"]
    assert p["conditions"][1]["days_met"] == 30
    assert {s["role"]: s["data_through"] for s in out["stations"]}["snowfall"] == ds[9].isoformat()
    assert any("snowfall station" in c and ds[9].isoformat() in c for c in out["caveats"])
    assert len(out["sources"]) == 2
