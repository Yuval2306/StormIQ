"""Daily weather history per hub (decision D-46).

NOAA GHCN-Daily observations for each hub's weather stations, stored in `daily_obs` and refreshed daily, so
the agent can answer questions about specific dates and periods ("what share of days in Denver last year had
snow?", "how hot was July 2023 in Phoenix?") instead of only long-term averages. Informational only: nothing
here feeds a risk score.

Stations come from the research-probe snapshot (the same stations the strategic indicators use):
temperature (TMAX/TMIN), snowfall (SNOW/SNWD) and precipitation (PRCP) may come from different stations.

Usage:
    uv run python -m app.history.weather ingest --since 1995-01-01 [--until 2026-12-06] [--hubs DEN,MIA]
    uv run python -m app.history.weather refresh --days 45
"""
from __future__ import annotations

import argparse
import json
import logging
import time
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from functools import lru_cache
from typing import Any, Literal

import httpx
from sqlalchemy import and_, func, or_, select

from app.config import get_settings
from app.db import get_engine, session_scope
from app.models import DailyObs

log = logging.getLogger("stormiq.history.weather")

EARLIEST = date(1995, 1, 1)
REFERENCE = (1995, 2024)            # normals: same calendar window averaged over these years
NORMAL_MIN_COVERAGE = 0.9           # a reference year counts only with ≥ 90% of days observed
COVERAGE_WARNING = 0.9              # below: values reported with a warning (totals understate)
STALE_DAYS = 10                     # a station whose last data is this far before the period end gets a caveat
COVERAGE_INSUFFICIENT = 0.5         # below: percentages and totals withheld
MAX_PERIODS = 40
MAX_CONDITIONS = 6
NCEI = "https://www.ncei.noaa.gov/access/services/data/v1"
STATION_URL = "https://www.ncei.noaa.gov/cdo-web/datasets/GHCND/stations/GHCND:{id}/detail"

Element = Literal["TMAX", "TMIN", "PRCP", "SNOW", "SNWD"]
Op = Literal["ge", "le", "gt", "lt"]
GroupBy = Literal["none", "year", "month", "winter_season"]

ELEMENTS: dict[str, dict[str, Any]] = {
    # role: which of the hub's stations measures it; col: daily_obs column; unit; decimals for totals/means
    "TMAX": {"role": "temp", "col": "tmax_f", "unit": "°F", "name": "daily high temperature"},
    "TMIN": {"role": "temp", "col": "tmin_f", "unit": "°F", "name": "daily low temperature"},
    "PRCP": {"role": "prcp", "col": "prcp_in", "unit": "in", "name": "precipitation (rain + melted snow)"},
    "SNOW": {"role": "snow", "col": "snow_in", "unit": "in", "name": "new snowfall"},
    "SNWD": {"role": "snow", "col": "snwd_in", "unit": "in", "name": "snow depth on the ground"},
}
ROLE_LABEL = {"temp": "temperature", "prcp": "precipitation", "snow": "snowfall"}
OPS = {"ge": (">=", lambda v, t: v >= t), "le": ("<=", lambda v, t: v <= t),
       "gt": (">", lambda v, t: v > t), "lt": ("<", lambda v, t: v < t)}
BASE_ELEMENTS = ("TMAX", "TMIN", "PRCP", "SNOW")  # always summarised

DEFINITIONS = [
    "Counts are calendar days with an observation at the station; days without one are excluded, not assumed dry.",
    ("Measurable snowfall is ≥ 0.1 in; measurable precipitation is ≥ 0.01 in. A 'trace' (too little to measure) "
     "is recorded as 0 and counted separately as trace-only days."),
    "Percentages are of days with data for that measurement, not of all calendar days.",
    "Normals average the same calendar window over 1995–2024, using only years with ≥ 90% of days observed.",
    "Observations come from the nearest suitable NOAA station, which can be several km from the hub.",
]


class WeatherHistoryError(ValueError):
    """A request the data can't answer (unknown hub, bad range, no data). The message is user-presentable."""


@dataclass(frozen=True)
class Condition:
    element: str
    op: str
    threshold: float
    label: str | None = None

    def __post_init__(self) -> None:
        if self.element not in ELEMENTS:
            raise WeatherHistoryError(f"Unknown measurement {self.element!r}; use one of {', '.join(ELEMENTS)}.")
        if self.op not in OPS:
            raise WeatherHistoryError(f"Unknown comparison {self.op!r}; use ge, le, gt or lt.")

    @property
    def text(self) -> str:
        if self.label:
            return self.label
        e = ELEMENTS[self.element]
        return f"{e['name']} {OPS[self.op][0]} {_fmt_num(self.threshold)} {e['unit']}"

    def test(self, v: float) -> bool:
        return OPS[self.op][1](v, self.threshold)


# ----------------------------------------------------------------------------------------------- stations

@lru_cache(maxsize=1)
def _snapshot() -> dict[str, Any]:
    return json.loads(get_settings().snapshot_path.read_text(encoding="utf-8"))


def stations_for(hub_id: str) -> dict[str, dict[str, Any] | None]:
    """{"temp": {...}, "snow": {...} | None, "prcp": {...}} — id, name, km (distance from the hub)."""
    h = _snapshot().get(hub_id.upper())
    if h is None:
        raise WeatherHistoryError(f"Unknown hub {hub_id!r}.")
    g = h.get("ghcn") or {}
    out: dict[str, dict[str, Any] | None] = {}
    for role in ("temp", "snow", "prcp"):
        st = g.get(f"{role}_station")
        out[role] = {"id": st["id"], "name": st.get("name", st["id"]), "km": st.get("km")} if st and st.get("id") else None
    return out


def all_station_ids(hub_ids: Iterable[str] | None = None) -> list[str]:
    ids: set[str] = set()
    for hub in hub_ids or _snapshot().keys():
        ids |= {s["id"] for s in stations_for(hub).values() if s}
    return sorted(ids)


# ----------------------------------------------------------------------------------------------- ingest

def _num(r: dict[str, Any], key: str) -> tuple[float | None, bool]:
    """(value, trace) for one GHCN element. Attributes are 'mflag,qflag,sflag[,time]'.
    Quality-flagged values and 'P' (missing, presumed zero) are treated as missing."""
    raw = r.get(key)
    if raw in (None, ""):
        return None, False
    parts = (r.get(f"{key}_ATTRIBUTES") or "").split(",")
    mflag = parts[0] if parts else ""
    qflag = parts[1] if len(parts) > 1 else ""
    if qflag or mflag == "P":
        return None, False
    try:
        v = float(raw)
    except ValueError:
        return None, False
    return v, mflag == "T"


def parse_rows(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for r in records:
        tmax, _ = _num(r, "TMAX")
        tmin, _ = _num(r, "TMIN")
        prcp, ptr = _num(r, "PRCP")
        snow, str_ = _num(r, "SNOW")
        snwd, _ = _num(r, "SNWD")
        if tmax is None and tmin is None and prcp is None and snow is None and snwd is None:
            continue
        rows.append({"station_id": r["STATION"], "obs_date": date.fromisoformat(r["DATE"]), "tmax_f": tmax,
                     "tmin_f": tmin, "prcp_in": prcp, "snow_in": snow, "snwd_in": snwd,
                     "prcp_trace": bool(ptr and prcp == 0), "snow_trace": bool(str_ and snow == 0)})
    return rows


def fetch_station(station_id: str, start: date, end: date, client: httpx.Client, attempts: int = 4) -> list[dict]:
    params = {"dataset": "daily-summaries", "stations": station_id, "startDate": start.isoformat(),
              "endDate": end.isoformat(), "dataTypes": "TMAX,TMIN,PRCP,SNOW,SNWD", "format": "json",
              "units": "standard", "includeAttributes": "true"}
    for i in range(attempts):
        try:
            r = client.get(NCEI, params=params)
            if r.status_code == 200:
                return r.json() if r.content.strip() else []
            if r.status_code < 500 and r.status_code != 429:
                raise RuntimeError(f"NCEI {r.status_code} for {station_id}")
        except (httpx.TimeoutException, httpx.TransportError) as e:
            log.warning("NCEI fetch %s attempt %d failed: %s", station_id, i + 1, type(e).__name__)
        time.sleep(2 ** (i + 1))
    raise RuntimeError(f"NCEI unavailable for {station_id} after {attempts} attempts")


def upsert(rows: list[dict[str, Any]], batch: int = 2000) -> int:
    """Insert or update rows (multi-row statements: one round trip per batch)."""
    if not rows:
        return 0
    dialect = get_engine().dialect.name
    if dialect == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    cols = ("tmax_f", "tmin_f", "prcp_in", "snow_in", "snwd_in", "prcp_trace", "snow_trace")
    n = 0
    with session_scope() as s:
        for i in range(0, len(rows), batch):
            chunk = rows[i:i + batch]
            stmt = insert(DailyObs).values(chunk)
            stmt = stmt.on_conflict_do_update(index_elements=["station_id", "date"],
                                              set_={c: stmt.excluded[c] for c in cols})
            s.execute(stmt)
            n += len(chunk)
    return n


def _chunks(start: date, end: date, years: int = 12) -> Iterator[tuple[date, date]]:
    s = start
    while s <= end:
        e = min(end, date(s.year + years, 1, 1) - timedelta(days=1))
        yield s, e
        s = e + timedelta(days=1)


def ingest(start: date, end: date, hub_ids: Iterable[str] | None = None,
           client: httpx.Client | None = None) -> dict[str, int]:
    """Fetch and store every station the given hubs use (all hubs by default). Returns rows per station."""
    own = client is None
    client = client or httpx.Client(timeout=120, headers={"User-Agent": get_settings().nws_user_agent})
    stats: dict[str, int] = {}
    try:
        for sid in all_station_ids(hub_ids):
            t0 = time.monotonic()
            n = 0
            for s, e in _chunks(start, end):
                n += upsert(parse_rows(fetch_station(sid, s, e, client)))
            stats[sid] = n
            log.info("station %s: %d rows in %.1fs", sid, n, time.monotonic() - t0)
    finally:
        if own:
            client.close()
    return stats


def refresh(days: int = 45, client: httpx.Client | None = None) -> dict[str, int]:
    """Re-fetch the recent window for all stations (NOAA adds and revises recent days).

    Small requests get a short timeout, so an NCEI outage blocks the worker for minutes, not most of an hour.
    """
    end = datetime.now(UTC).date()
    own = client is None
    client = client or httpx.Client(timeout=30, headers={"User-Agent": get_settings().nws_user_agent})
    try:
        return ingest(end - timedelta(days=days), end, client=client)
    finally:
        if own:
            client.close()


# ----------------------------------------------------------------------------------------------- query

def _fmt_num(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else str(x)


def _r(x: float | None, nd: int) -> float | None:
    if x is None:
        return None
    v = round(x, nd)
    return 0.0 if v == 0 else v


def _shift(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:  # Feb 29 → Feb 28 in a non-leap year
        return date(d.year + years, 2, 28)


def _periods(start: date, end: date, group_by: str) -> list[tuple[str, date, date]]:
    out: list[tuple[str, date, date]] = []
    if group_by == "none":
        out.append((f"{start.isoformat()}–{end.isoformat()}", start, end))
    elif group_by == "year":
        for y in range(start.year, end.year + 1):
            out.append((str(y), max(start, date(y, 1, 1)), min(end, date(y, 12, 31))))
    elif group_by == "month":
        y, m = start.year, start.month
        while date(y, m, 1) <= end:
            nxt = date(y + (m == 12), m % 12 + 1, 1)
            out.append((f"{y}-{m:02d}", max(start, date(y, m, 1)), min(end, nxt - timedelta(days=1))))
            y, m = nxt.year, nxt.month
    elif group_by == "winter_season":
        first = start.year if start.month >= 7 else start.year - 1
        last = end.year if end.month >= 7 else end.year - 1
        for sy in range(first, last + 1):
            out.append((f"{sy}–{str(sy + 1)[-2:]}", max(start, date(sy, 7, 1)), min(end, date(sy + 1, 6, 30))))
    else:
        raise WeatherHistoryError(f"Unknown grouping {group_by!r}; use none, year, month or winter_season.")
    return out


def _reference_windows(s: date, e: date) -> list[tuple[int, date, date]]:
    """The same calendar window in each reference year, kept only if it lies inside 1995–2024."""
    out = []
    for y in range(REFERENCE[0], REFERENCE[1] + 1):
        rs, re_ = _shift(s, y - s.year), _shift(e, y - s.year)
        if rs >= date(REFERENCE[0], 1, 1) and re_ <= date(REFERENCE[1], 12, 31):
            out.append((y, rs, re_))
    return out


def _merge(ranges: list[tuple[date, date]]) -> list[tuple[date, date]]:
    out: list[tuple[date, date]] = []
    for s, e in sorted(ranges):
        if out and s <= out[-1][1] + timedelta(days=1):
            out[-1] = (out[-1][0], max(out[-1][1], e))
        else:
            out.append((s, e))
    return out


Series = dict[str, dict[date, tuple[float, bool]]]


def _load(stations: dict[str, dict | None], ranges: list[tuple[date, date]], elements: set[str]) -> Series:
    series: Series = {el: {} for el in elements}
    by_station: dict[str, list[str]] = {}
    for el in elements:
        st = stations[ELEMENTS[el]["role"]]
        if st:
            by_station.setdefault(st["id"], []).append(el)
    if not by_station:
        return series
    cols = [DailyObs.station_id, DailyObs.obs_date, DailyObs.tmax_f, DailyObs.tmin_f, DailyObs.prcp_in,
            DailyObs.snow_in, DailyObs.snwd_in, DailyObs.prcp_trace, DailyObs.snow_trace]
    span = or_(*[and_(DailyObs.obs_date >= s, DailyObs.obs_date <= e) for s, e in _merge(ranges)])
    with session_scope() as db:
        rows = db.execute(select(*cols).where(DailyObs.station_id.in_(list(by_station)), span)).all()
    for r in rows:
        for el in by_station.get(r.station_id, []):
            v = getattr(r, ELEMENTS[el]["col"])
            if v is not None:
                trace = (r.snow_trace if el == "SNOW" else r.prcp_trace if el == "PRCP" else False) and v == 0
                series[el][r.obs_date] = (v, bool(trace))
    return series


def _last_dates(stations: dict[str, dict | None]) -> dict[str, date]:
    """The last stored observation date per station."""
    ids = [s["id"] for s in stations.values() if s]
    if not ids:
        return {}
    with session_scope() as db:
        q = select(DailyObs.station_id, func.max(DailyObs.obs_date)).where(DailyObs.station_id.in_(ids))
        return dict(db.execute(q.group_by(DailyObs.station_id)).all())


def _days(s: date, e: date) -> list[date]:
    return [s + timedelta(days=i) for i in range((e - s).days + 1)]


def _window(series: Series, s: date, e: date, conditions: list[Condition], available: set[str]) -> dict:
    """Unrounded statistics for one window."""
    days = _days(s, e)
    out: dict[str, Any] = {"calendar_days": len(days), "cov": {}, "cond": [], "agg": {}}
    vals: dict[str, list[tuple[date, float, bool]]] = {}
    for el in series:
        vals[el] = [(d, *series[el][d]) for d in days if d in series[el]]
        out["cov"][el] = len(vals[el]) / len(days) if el in available else None
    for c in conditions:
        v = vals.get(c.element, [])
        out["cond"].append({"met": sum(1 for _, x, _t in v if c.test(x)), "with_data": len(v),
                            "trace": sum(1 for _, x, t in v if t and x == 0)})
    a = out["agg"]
    for el, key in (("PRCP", "total_precip_in"), ("SNOW", "total_snow_in")):
        if el in available:
            a[key] = sum(x for _, x, _t in vals[el])
    for el, key, pick in (("TMAX", "max_tmax_f", max), ("TMIN", "min_tmin_f", min),
                          ("PRCP", "max_1day_precip_in", max), ("SNOW", "max_1day_snow_in", max)):
        if el in available and vals[el]:
            best = pick(x for _, x, _t in vals[el])
            a[key] = (best, next(d for d, x, _t in vals[el] if x == best))
    for el, key in (("TMAX", "mean_tmax_f"), ("TMIN", "mean_tmin_f")):
        if el in available and vals[el]:
            a[key] = sum(x for _, x, _t in vals[el]) / len(vals[el])
    return out


AGG_ELEMENT = {"total_precip_in": "PRCP", "total_snow_in": "SNOW", "max_tmax_f": "TMAX", "min_tmin_f": "TMIN",
               "max_1day_precip_in": "PRCP", "max_1day_snow_in": "SNOW", "mean_tmax_f": "TMAX", "mean_tmin_f": "TMIN"}
AGG_DECIMALS = {"total_precip_in": 2, "total_snow_in": 1, "max_tmax_f": 0, "min_tmin_f": 0,
                "max_1day_precip_in": 2, "max_1day_snow_in": 1, "mean_tmax_f": 1, "mean_tmin_f": 1}
NORMAL_AGGS = ("total_precip_in", "total_snow_in", "mean_tmax_f", "mean_tmin_f")
COND_DECIMALS = {"TMAX": 0, "TMIN": 0, "PRCP": 2, "SNOW": 1, "SNWD": 1}


def weather_history(hub_id: str, start: date, end: date, conditions: list[Condition] | None = None,
                    group_by: GroupBy = "none", compare_to_normal: bool = False) -> dict[str, Any]:
    """Deterministic daily-weather statistics for one hub over [start, end] (inclusive)."""
    conditions = list(conditions or [])
    if len(conditions) > MAX_CONDITIONS:
        raise WeatherHistoryError(f"At most {MAX_CONDITIONS} conditions per request.")
    if start > end:
        raise WeatherHistoryError("The start date is after the end date.")
    if start < EARLIEST:
        raise WeatherHistoryError(f"Daily history starts on {EARLIEST.isoformat()}; ask for a later start date.")
    stations = stations_for(hub_id)
    from app.services.strategic import hubs

    info = hubs().get(hub_id.upper())
    if info is None:
        raise WeatherHistoryError(f"Unknown hub {hub_id!r}.")

    last = _last_dates(stations)
    through = max(last.values(), default=None)
    if through is None or start > through:
        raise WeatherHistoryError(f"No observations yet for this period; data runs through {through or 'n/a'}.")
    requested_end = end
    end = min(end, through)
    periods = _periods(start, end, group_by)
    if len(periods) > MAX_PERIODS:
        raise WeatherHistoryError(f"That is {len(periods)} periods; the limit is {MAX_PERIODS}. "
                                  "Use a shorter range or a coarser grouping (year or winter_season).")

    elements = set(BASE_ELEMENTS) | {c.element for c in conditions}
    available = {el for el in elements if stations[ELEMENTS[el]["role"]]}
    normal_ok = compare_to_normal and all((e - s).days < 366 for _, s, e in periods)
    ranges = [(start, end)]
    refs = {label: _reference_windows(s, e) for label, s, e in periods} if normal_ok else {}
    for wins in refs.values():
        ranges += [(rs, re_) for _, rs, re_ in wins]
    series = _load(stations, ranges, elements)

    caveats: list[str] = []
    if end < requested_end:
        caveats.append(f"NOAA data runs through {through.isoformat()}; the period was shortened to end there.")
    for el in sorted(elements - available):
        caveats.append(f"{ELEMENTS[el]['name'].capitalize()} is not available: no {ROLE_LABEL[ELEMENTS[el]['role']]} "
                       "station was selected for this hub.")
    for role in ("temp", "prcp", "snow"):
        st = stations[role]
        if not st or not any(ELEMENTS[el]["role"] == role for el in available):
            continue
        st_last = last.get(st["id"])
        if st_last is None or (end - st_last).days > STALE_DAYS:
            names = ", ".join(ELEMENTS[el]["name"] for el in sorted(available) if ELEMENTS[el]["role"] == role)
            caveats.append(f"The {ROLE_LABEL[role]} station ({st['name']}) has data only through "
                           f"{st_last.isoformat() if st_last else 'n/a'}; {names} after that date is missing.")
    if compare_to_normal and not normal_ok:
        caveats.append("Normals compare windows of up to one year; group by year or month to compare longer ranges.")

    out_periods = []
    for label, s, e in periods:
        w = _window(series, s, e, conditions, available)
        coverage = {}
        status: dict[str, str] = {}
        for el in sorted(elements):
            cov = w["cov"][el]
            if cov is None:
                coverage[el] = {"available": False}
                status[el] = "unavailable"
                continue
            st = "insufficient" if cov < COVERAGE_INSUFFICIENT else "warning" if cov < COVERAGE_WARNING else "ok"
            status[el] = st
            coverage[el] = {"days_with_data": round(cov * w["calendar_days"]), "pct": _r(cov * 100, 1),
                            **({"coverage_warning": True} if st == "warning" else {}),
                            **({"insufficient": True} if st == "insufficient" else {})}
        # reference statistics for this window
        ref_stats = []
        if normal_ok:
            for _y, rs, re_ in refs[label]:
                ref_stats.append(_window(series, rs, re_, conditions, available))

        conds = []
        for i, c in enumerate(conditions):
            cw = w["cond"][i]
            st = status[c.element]
            entry: dict[str, Any] = {"label": c.text, "element": c.element, "op": c.op, "threshold": c.threshold,
                                     "unit": ELEMENTS[c.element]["unit"]}
            if st == "unavailable":
                entry["available"] = False
                conds.append(entry)
                continue
            entry |= {"days_met": cw["met"], "days_with_data": cw["with_data"],
                      "pct_of_days_with_data": None if st == "insufficient" or not cw["with_data"]
                      else _r(100 * cw["met"] / cw["with_data"], 1)}
            if c.element in ("SNOW", "PRCP"):
                entry["trace_only_days"] = cw["trace"]
            if normal_ok and st != "insufficient":
                good = [r for r in ref_stats if (r["cov"][c.element] or 0) >= NORMAL_MIN_COVERAGE]
                if good:
                    avg_met = _r(sum(r["cond"][i]["met"] for r in good) / len(good), 1)
                    avg_pct = _r(sum(100 * r["cond"][i]["met"] / r["cond"][i]["with_data"] for r in good) / len(good), 1)
                    entry["normal"] = {"days_met_avg": avg_met, "pct_avg": avg_pct, "years_used": len(good)}
                    entry["vs_normal"] = {"days_met": _r(entry["days_met"] - avg_met, 1),
                                          **({"pct_points": _r(entry["pct_of_days_with_data"] - avg_pct, 1)}
                                             if entry["pct_of_days_with_data"] is not None else {})}
            conds.append(entry)

        aggs: dict[str, Any] = {}
        for key, nd in AGG_DECIMALS.items():
            el = AGG_ELEMENT[key]
            if status.get(el) in ("unavailable", "insufficient") or key not in w["agg"]:
                aggs[key] = None
                continue
            v = w["agg"][key]
            aggs[key] = {"value": _r(v[0], nd), "date": v[1].isoformat()} if isinstance(v, tuple) else _r(v, nd)
        normals: dict[str, Any] = {}
        if normal_ok:
            for key in NORMAL_AGGS:
                el = AGG_ELEMENT[key]
                good = [r for r in ref_stats if (r["cov"].get(el) or 0) >= NORMAL_MIN_COVERAGE and key in r["agg"]]
                if aggs.get(key) is None or not good:
                    continue
                nd = AGG_DECIMALS[key]
                avg = _r(sum(r["agg"][key] for r in good) / len(good), nd)
                normals[key] = {"avg": avg, "years_used": len(good), "vs_normal": _r(aggs[key] - avg, nd)}
        p: dict[str, Any] = {"label": label, "start": s.isoformat(), "end": e.isoformat(),
                             "calendar_days": w["calendar_days"], "coverage": coverage, "conditions": conds,
                             "aggregates": aggs}
        if normal_ok:
            p["normals"] = normals
        if any(v == "warning" for v in status.values()):
            p["caveat"] = "Some measurements are missing on more than 10% of days; totals may understate."
        out_periods.append(p)

    used_roles = {ELEMENTS[el]["role"] for el in available}
    station_out, sources, seen = [], [], set()
    for role in ("temp", "prcp", "snow"):
        st = stations[role]
        if role not in used_roles or not st:
            continue
        station_out.append({"role": ROLE_LABEL[role], "elements": [el for el in sorted(available)
                                                                    if ELEMENTS[el]["role"] == role],
                            "station_id": st["id"], "station_name": st["name"], "distance_km": st["km"],
                            "data_through": last[st["id"]].isoformat() if st["id"] in last else None})
        if st["id"] not in seen:
            seen.add(st["id"])
            sources.append({"name": "NOAA NCEI GHCN-Daily", "station_id": st["id"], "station_name": st["name"],
                            "distance_km": st["km"], "period": f"{start.isoformat()}–{end.isoformat()}",
                            **({"reference_period": f"{REFERENCE[0]}–{REFERENCE[1]}"} if normal_ok else {}),
                            "url": STATION_URL.format(id=st["id"])})

    return {
        "hub": {"hub_id": info.id, "name": info.name_en, "name_he": info.name_he},
        "start": start.isoformat(), "end": end.isoformat(), "requested_end": requested_end.isoformat(),
        "end_clamped": end < requested_end, "data_through": through.isoformat(), "group_by": group_by,
        "units": {"temperature": "°F", "precipitation": "in", "snowfall": "in", "snow_depth": "in"},
        "stations": station_out,
        "conditions": [{"label": c.text, "element": c.element, "op": c.op, "threshold": c.threshold} for c in conditions],
        "periods": out_periods,
        "definitions": DEFINITIONS,
        "caveats": caveats,
        "sources": sources,
        "informational": "Observed history; it does not feed any risk score.",
    }


# ----------------------------------------------------------------------------------------------- CLI

def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m app.history.weather")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("ingest", help="fetch a date range for all (or some) hubs' stations")
    a.add_argument("--since", type=date.fromisoformat, default=EARLIEST)
    a.add_argument("--until", type=date.fromisoformat, default=None)
    a.add_argument("--hubs", default="", help="comma-separated hub IDs (default: all)")
    r = sub.add_parser("refresh", help="re-fetch the most recent days for every station")
    r.add_argument("--days", type=int, default=45)
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    t0 = time.monotonic()
    if args.cmd == "ingest":
        hubs_ = [h.strip().upper() for h in args.hubs.split(",") if h.strip()] or None
        stats = ingest(args.since, args.until or datetime.now(UTC).date(), hubs_)
    else:
        stats = refresh(args.days)
    print(json.dumps({"stations": len(stats), "rows": sum(stats.values()), "seconds": round(time.monotonic() - t0),
                      "per_station": stats}, indent=1))


if __name__ == "__main__":
    main()
