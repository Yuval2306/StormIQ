"""Where every number came from: datasets plus the exact records behind a tool result, with official links.

Built deterministically from the tool's inputs and outputs (never by the model), attached to each tool
result as `sources`, and shown under each answer. Works for any hub: station IDs come from the probe
snapshot, zones and counties from the hub table.
"""
from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

from app.config import get_settings
from app.services.strategic import hubs

DATASETS: dict[str, dict] = {
    "ghcn": {"name": "NOAA NCEI GHCN-Daily (weather station records)", "period": "1995–2024 averages",
             "url": "https://www.ncei.noaa.gov/products/land-based-station/global-historical-climatology-network-daily"},
    "hurdat": {"name": "NOAA National Hurricane Center HURDAT2 (storm tracks)", "period": "1950–2025",
               "url": "https://www.nhc.noaa.gov/data/#hurdat"},
    "fema": {"name": "OpenFEMA Disaster Declarations", "period": "since 1990",
             "url": "https://www.fema.gov/openfema-data-page/disaster-declarations-summaries-v2"},
    "nri": {"name": "FEMA National Risk Index", "period": "Dec 2025 release",
            "url": "https://hazards.fema.gov/nri/data-resources"},
    "ghcn_daily": {"name": "NOAA NCEI GHCN-Daily (daily station observations)", "period": "daily, since 1995",
                   "url": "https://www.ncei.noaa.gov/products/land-based-station/global-historical-climatology-network-daily"},
    "iem": {"name": "NWS warnings archive (Iowa Environmental Mesonet)", "period": "since 2005",
            "url": "https://mesonet.agron.iastate.edu/vtec/"},
    "nws": {"name": "NOAA National Weather Service active alerts", "period": "live, polled every 10 minutes",
            "url": "https://www.weather.gov/alerts"},
}


@lru_cache(maxsize=1)
def _probe() -> dict:
    return json.loads(get_settings().snapshot_path.read_text(encoding="utf-8"))


def _stations(hub_id: str) -> list[dict]:
    g = (_probe().get(hub_id) or {}).get("ghcn") or {}
    seen: dict[str, dict] = {}
    for role, what in (("temp_station", "temperature"), ("prcp_station", "rain"), ("snow_station", "snow")):
        st = g.get(role) or {}
        if not st.get("id"):
            continue
        rec = seen.setdefault(st["id"], {"id": st["id"], "name": st.get("name"), "km": st.get("km"), "for": []})
        rec["for"].append(what)
    return list(seen.values())


def station_record(st: dict, hub_name: str) -> dict:
    name = (st.get("name") or st["id"]).split(",")[0].title()
    return {"label": f"{hub_name}: {name} station ({', '.join(st['for'])}), {st.get('km')} km from the hub",
            "url": f"https://www.ncei.noaa.gov/cdo-web/datasets/GHCND/stations/GHCND:{st['id']}/detail"}


def _hub_ids(tool_input: Any, result: dict) -> list[str]:
    ids: list[str] = []
    if isinstance(tool_input, dict):
        v = tool_input.get("hub_ids") or tool_input.get("hub_id")
        ids += [v] if isinstance(v, str) else list(v or [])
    for row in result.get("hubs", []) if isinstance(result.get("hubs"), list) else []:
        if isinstance(row, dict) and row.get("hub_id"):
            ids.append(row["hub_id"])
    if isinstance(result.get("hub"), dict) and result["hub"].get("hub_id"):
        ids.append(result["hub"]["hub_id"])
    if result.get("hub_id"):
        ids.append(result["hub_id"])
    known = hubs()
    return [i for i in dict.fromkeys(ids) if i in known][:8]


def _ds(key: str, records: list[dict] | None = None) -> dict:
    return {**DATASETS[key], **({"records": records} if records else {})}


def sources_for(tool: str, tool_input: Any, result: dict) -> list[dict]:
    """Datasets and specific records for one tool result."""
    hs = hubs()
    ids = _hub_ids(tool_input, result)
    if tool in ("rank_hubs", "get_hub_risk", "compare_hubs", "what_if_weights") and result.get("lens") != "operational":
        stations = [station_record(st, hs[h].name_en) for h in ids for st in _stations(h)]
        counties = [{"label": f"{hs[h].name_en}: {hs[h].county} County, {hs[h].state} (FIPS {hs[h].county_fips})",
                     "url": DATASETS["nri"]["url"]} for h in ids]
        out = [_ds("ghcn", stations), _ds("hurdat"), _ds("fema", counties), _ds("nri", counties)]
        if tool == "get_hub_risk" and isinstance(tool_input, dict) and tool_input.get("lens") in ("operational", "both"):
            out.append(_ds("nws", [nws_record(h) for h in ids]))
        return out
    if tool in ("rank_hubs", "get_active_alerts", "get_hub_risk"):
        alert_hubs = ids or sorted({a["hub_id"] for a in result.get("alerts", []) if a.get("hub_id") in hs})[:8]
        return [_ds("nws", [nws_record(h) for h in alert_hubs])]
    if tool in ("get_storm_history", "shared_storms"):
        seasons = sorted({s["year"] for s in result.get("storms", []) if s.get("year", 0) >= 1958}, reverse=True)
        for p in result.get("pairs", []) if isinstance(result.get("pairs"), list) else []:
            seasons += [s["year"] for s in p.get("shared_storms", []) if isinstance(s, dict) and s.get("year", 0) >= 1958]
        recs = [{"label": f"NHC storm reports, {y} season",
                 "url": f"https://www.nhc.noaa.gov/data/tcr/index.php?season={y}&basin=atl"}
                for y in sorted(set(seasons), reverse=True)[:12]]
        return [_ds("hurdat", recs)]
    if tool == "get_weather_history":
        recs = [{"label": f"{r.get('station_name', r['station_id']).split(',')[0].title()} station "
                          f"({r['station_id']}), {r.get('distance_km')} km from the hub: daily data {r.get('period')}",
                 "url": r["url"]} for r in result.get("web_sources", []) if r.get("url")]
        return [{**_ds("ghcn_daily", recs), "period": f"{result.get('start')} to {result.get('end')}"}]
    if tool == "get_alert_history":
        recs = [{"label": f"{e['type']}, {e['start_local'][:10]}", "url": e["link"]}
                for e in result.get("events", [])[:12] if e.get("link")]
        per = result.get("period") or {}
        return [{**_ds("iem", recs), "period": f"{per.get('start')} to {per.get('end')}"}]
    return []


def nws_record(hub_id: str) -> dict:
    h = hubs()[hub_id]
    return {"label": f"{h.name_en}: NWS forecast and active alerts (zone {h.nws_zone or '—'})",
            "url": f"https://forecast.weather.gov/MapClick.php?lat={h.lat:.4f}&lon={h.lon:.4f}"}


def merge(sources: list[dict]) -> list[dict]:
    """Combine sources from several tool results: one entry per dataset, records de-duplicated."""
    out: dict[str, dict] = {}
    for s in sources:
        cur = out.setdefault(s["name"], {k: v for k, v in s.items() if k != "records"})
        if s.get("records"):
            have = {r["label"] for r in cur.setdefault("records", [])}
            cur["records"] += [r for r in s["records"] if r["label"] not in have]
    return list(out.values())
