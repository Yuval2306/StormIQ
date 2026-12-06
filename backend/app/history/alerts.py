"""NWS warning / watch / advisory history for any hub and any date range since 2005.

Source: the Iowa Environmental Mesonet (IEM) archive of every NWS VTEC product
(https://mesonet.agron.iastate.edu/vtec/), queried by the hub's location: the archive matches the point against
the NWS zone and county shapes valid at the time of each product, so zone renumbering never drops years.

Informational only: nothing here feeds a StormIQ score.
"""
from __future__ import annotations

import threading
import time
from collections import Counter, defaultdict
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from app.services.strategic import hubs

IEM = "https://mesonet.agron.iastate.edu"
ARCHIVE_START = date(2005, 1, 1)
_UA = {"User-Agent": "StormIQ/0.1 (weather risk research tool)"}
_TTL = 6 * 3600

SIGNIFICANCE = {"W": "warning", "A": "watch", "Y": "advisory", "S": "statement", "O": "outlook", "F": "forecast",
                "N": "synopsis"}
LEVELS = {"warnings": {"W"}, "warnings_and_watches": {"W", "A"}, "all": {"W", "A", "Y", "S"}}

# VTEC phenomena codes by hazard family (old codes kept so early years count too).
GROUPS: dict[str, set[str]] = {
    "winter": {"WS", "BZ", "WW", "IS", "LE", "SQ", "ZR", "HS", "IP", "SB", "LB", "SN"},
    "cold": {"WC", "EC", "CW", "HZ", "FZ", "FR"},
    "heat": {"HT", "EH", "XH"},
    "flood": {"FF", "FL", "FA", "CF", "LS", "HY"},
    "tropical": {"HU", "TR", "TY", "SS", "HI", "TI"},
    "thunderstorm_tornado": {"SV", "TO"},
    "wind": {"HW", "WI", "EW", "LW", "DS", "DU"},
    "fog_smoke": {"FG", "ZF", "SM"},
    "fire": {"FW"},
}
_MARINE = {"MA", "GL", "SC", "SE", "SI", "SR", "SW", "HF", "MF", "MH", "MS", "RB", "UP", "ZY", "BW"}

_STATE_TZ = {
    "AL": "America/Chicago", "AZ": "America/Phoenix", "CA": "America/Los_Angeles", "CO": "America/Denver",
    "CT": "America/New_York", "DC": "America/New_York", "DE": "America/New_York", "FL": "America/New_York",
    "GA": "America/New_York", "IA": "America/Chicago", "ID": "America/Boise", "IL": "America/Chicago",
    "IN": "America/Indiana/Indianapolis", "KS": "America/Chicago", "KY": "America/New_York", "LA": "America/Chicago",
    "MA": "America/New_York", "MD": "America/New_York", "ME": "America/New_York", "MI": "America/Detroit",
    "MN": "America/Chicago", "MO": "America/Chicago", "MS": "America/Chicago", "MT": "America/Denver",
    "NC": "America/New_York", "ND": "America/Chicago", "NE": "America/Chicago", "NH": "America/New_York",
    "NJ": "America/New_York", "NM": "America/Denver", "NV": "America/Los_Angeles", "NY": "America/New_York",
    "OH": "America/New_York", "OK": "America/Chicago", "OR": "America/Los_Angeles", "PA": "America/New_York",
    "RI": "America/New_York", "SC": "America/New_York", "SD": "America/Chicago", "TN": "America/Chicago",
    "TX": "America/Chicago", "UT": "America/Denver", "VA": "America/New_York", "VT": "America/New_York",
    "WA": "America/Los_Angeles", "WI": "America/Chicago", "WV": "America/New_York", "WY": "America/Denver",
}
# Eastern Tennessee is on Eastern time; every other state above has one zone at the hubs' locations.
_TZ_OVERRIDES = {("TN", "Knox"): "America/New_York", ("TN", "Hamilton"): "America/New_York"}


class AlertHistoryError(ValueError):
    """Bad input (message is safe to show)."""


class ArchiveUnavailable(RuntimeError):
    """IEM could not be reached; the message is safe to show."""


def group_of(phenomena: str) -> str:
    return next((g for g, codes in GROUPS.items() if phenomena in codes), "marine" if phenomena in _MARINE else "other")


# ---------------------------------------------------------------- archive access (cached per hub)

_cache: dict[str, tuple[float, list[dict]]] = {}
_lock = threading.Lock()


def _get_json(client: httpx.Client, path: str, params: dict) -> Any:
    last: Exception | None = None
    for attempt in range(3):
        try:
            r = client.get(f"{IEM}{path}", params=params)
            r.raise_for_status()
            return r.json()
        except (httpx.HTTPError, ValueError) as e:
            last = e
            time.sleep(0.5 * (attempt + 1))
    raise ArchiveUnavailable("The NWS alert archive (Iowa Environmental Mesonet) is not responding right now; "
                             "please try again in a few minutes.") from last


def events_at(hub_id: str) -> list[dict]:
    """Every VTEC product whose area contained the hub's location when it was issued (2005 to today).

    The archive matches the point against the zone and county shapes valid at the time, so renumbered
    NWS zones are handled for any hub. Cached for 6 hours."""
    with _lock:
        hit = _cache.get(hub_id)
        if hit and time.monotonic() - hit[0] < _TTL:
            return hit[1]
    h = hubs()[hub_id]
    with httpx.Client(timeout=httpx.Timeout(60, connect=10), headers=_UA) as client:
        data = _get_json(client, "/json/vtec_events_bypoint.py",
                         {"lat": f"{h.lat:.4f}", "lon": f"{h.lon:.4f}", "sdate": ARCHIVE_START.isoformat(),
                          "edate": (datetime.now(UTC).date() + timedelta(days=2)).isoformat()})
    events = data.get("events", []) if isinstance(data, dict) else []
    with _lock:
        _cache[hub_id] = (time.monotonic(), events)
    return events


# ---------------------------------------------------------------- analysis

def _tz(hub_id: str) -> ZoneInfo:
    h = hubs()[hub_id]
    return ZoneInfo(_TZ_OVERRIDES.get((h.state, h.county.removesuffix(" County")), _STATE_TZ.get(h.state, "UTC")))


def _ts(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s)
    except ValueError:
        return None


def _season(d: date) -> str:
    if d.month in (12, 1, 2):
        y = d.year if d.month == 12 else d.year - 1
        return f"Winter {y}–{str(y + 1)[-2:]}"
    return {3: "Spring", 4: "Spring", 5: "Spring", 6: "Summer", 7: "Summer", 8: "Summer"}.get(d.month, "Fall") + f" {d.year}"


def _period_key(d: date, group_by: str) -> str:
    return {"year": str(d.year), "month": f"{d.year}-{d.month:02d}", "season": _season(d)}.get(group_by, "all")


def _parse_day(s: str, name: str) -> date:
    try:
        return date.fromisoformat(s)
    except (TypeError, ValueError):
        raise AlertHistoryError(f"{name} must be a date like 2024-01-31; got {s!r}") from None


def alert_history(hub_id: str, start: str, end: str, hazard_group: str = "all", level: str = "warnings",
                  group_by: str = "year", max_events: int = 25) -> dict[str, Any]:
    hs = hubs()
    hid = str(hub_id).strip().upper()
    if hid not in hs:
        raise AlertHistoryError(f"unknown hub id {hub_id!r}; valid: {sorted(hs)}")
    if hazard_group != "all" and hazard_group not in GROUPS:
        raise AlertHistoryError(f"hazard_group must be 'all' or one of {sorted(GROUPS)}")
    if level not in LEVELS:
        raise AlertHistoryError(f"level must be one of {sorted(LEVELS)}")
    tz = _tz(hid)
    today = datetime.now(tz).date()
    s, e = _parse_day(start, "start_date"), _parse_day(end, "end_date")
    if s > e:
        raise AlertHistoryError("start_date is after end_date")
    clipped = []
    if s < ARCHIVE_START:
        s = ARCHIVE_START
        clipped.append(f"The archive starts on {ARCHIVE_START.isoformat()}; earlier dates were not counted.")
    if e > today:
        e = today
        clipped.append(f"Counted up to today ({today.isoformat()}).")
    if s > e:
        raise AlertHistoryError(f"No archive coverage for that range (the archive covers {ARCHIVE_START} to today).")

    h = hs[hid]
    events = events_at(hid)

    sigs = LEVELS[level]
    seen: set[tuple] = set()
    rows: list[dict] = []
    codes: Counter = Counter()
    for ev in events:
        ph, sig = ev.get("phenomena", ""), ev.get("significance", "")
        if sig not in sigs or group_of(ph) == "marine":
            continue
        if hazard_group != "all" and ph not in GROUPS[hazard_group]:
            continue
        issued, expires = _ts(ev.get("issue")), _ts(ev.get("expire"))
        if not issued:
            continue
        key = (ev.get("wfo"), ph, sig, ev.get("eventid"), issued.year)
        if key in seen:
            continue
        li = issued.astimezone(tz)
        le = (expires or issued).astimezone(tz)
        if li.date() > e or le.date() < s:
            continue
        seen.add(key)
        if ev.get("ugc"):
            codes[ev["ugc"]] += 1
        name = ev.get("name") or f"{ev.get('ph_name', ph)} {SIGNIFICANCE.get(sig, sig)}".title()
        rows.append({"type": name, "group": group_of(ph), "level": SIGNIFICANCE.get(sig, sig),
                     "start": li, "end": max(le, li), "office": ev.get("wfo"),
                     "link": f"{IEM}{ev['url']}" if str(ev.get("url", "")).startswith("/") else None})

    rows.sort(key=lambda r: r["start"], reverse=True)
    days_by_type: dict[str, set[date]] = defaultdict(set)
    days_all: set[date] = set()
    per: dict[str, dict] = {}
    for r in rows:
        d0, d1 = max(r["start"].date(), s), min(r["end"].date(), e, today)
        span = {d0 + timedelta(days=i) for i in range((d1 - d0).days + 1)} if d1 >= d0 else {d0}
        days_by_type[r["type"]] |= span
        days_all |= span
        p = per.setdefault(_period_key(max(r["start"].date(), s), group_by), {"count": 0, "types": Counter()})
        p["count"] += 1
        p["types"][r["type"]] += 1

    counts = Counter(r["type"] for r in rows)
    out: dict[str, Any] = {
        "hub_id": hid, "hub_name": h.name_en,
        "period": {"start": s.isoformat(), "end": e.isoformat(), "days": (e - s).days + 1},
        "filter": {"hazard_group": hazard_group, "level": level},
        "total_products": len(rows),
        "days_with_any_in_effect": len(days_all),
        "by_type": [{"type": t, "count": c, "days_in_effect": len(days_by_type[t])} for t, c in counts.most_common()],
        "events_listed": len(rows[:max_events]),
        "events": [{"type": r["type"], "level": r["level"], "start_local": r["start"].strftime("%Y-%m-%d %H:%M"),
                    "end_local": r["end"].strftime("%Y-%m-%d %H:%M"), "office": r["office"], "link": r["link"]}
                   for r in rows[:max_events]],
        "coverage": {
            "nws_codes_matched": [{"code": c, "kind": "county" if c[2] == "C" else "zone", "products": n}
                                  for c, n in codes.most_common()],
            "time_zone": str(tz),
            "method": "Products whose NWS zone or county shape (as valid at the time) contained the hub location.",
            "notes": [*clipped,
                      ("Counts are NWS products (each warning, watch or advisory once, however often it was updated); "
                       "days_in_effect counts local calendar days on which at least one was in effect."),
                      "Marine products are excluded."],
        },
    }
    if any(r["type"] == "Flood Warning" for r in rows):
        out["coverage"]["notes"].append(
            "River Flood Warnings are issued per river gauge, so several can be in effect in the same county at "
            "once; their count reflects river points as well as flood events.")
    if group_by != "none":
        out["by_period"] = [{"period": k, "count": v["count"], "top_types": dict(v["types"].most_common(4))}
                            for k, v in sorted(per.items(), key=lambda kv: _sort_key(kv[0]))]
        out["group_by"] = group_by
    return out


def _sort_key(k: str) -> tuple:
    parts = k.split()
    if len(parts) == 2:  # season: "Winter 2024–25" starts in Dec 2024, after "Fall 2024"
        y = int(parts[1].split("–")[0])
        return (y, {"Spring": 1, "Summer": 2, "Fall": 3, "Winter": 4}[parts[0]])
    return (k,)
