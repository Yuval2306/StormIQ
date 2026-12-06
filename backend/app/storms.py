"""Storm-level hurricane history behind the hub hurricane counts (NOAA HURDAT2, within 100 km, since 1950).

Reads the frozen file written by scripts/build_storm_history.py (path: settings.storms_path). Pure and
deterministic: the same file always gives the same answers. **Informational only: nothing here feeds a score.**

Definitions (same rules as the snapshot counts `hurricanes_100km_since1950` / `trop_storms_100km_since1950`):
- A storm is *within 100 km* of a hub if any point of its best track, interpolated every ~10 km, is.
- It is *hurricane-force* at the hub if some such point within 100 km has wind >= 64 kt, and *TS-force* if
  >= 34 kt (so every hurricane-force storm is also TS-force), whatever its tropical/extratropical status.
- Storms that came within 100 km only below 34 kt are listed too, but count toward neither number.
- Shared storm (pair of hubs): hurricane-force at both hubs (shared hurricane-force), or TS-force at both
  (shared TS-force). Not necessarily at the same time or the same intensity.
- share = shared hurricane-force storms / the smaller of the two hubs' hurricane-force counts; None when that
  count is 0. 1.0 means every hurricane-force storm at the less-exposed hub also hit the other one.
  share_ts_force is the same with TS-force storms.
"""
from __future__ import annotations

import json
from functools import lru_cache
from itertools import combinations
from typing import Any

from app.config import get_settings

MIN_SHARED_HUBS, MAX_SHARED_HUBS = 2, 6
SHARE_DEFINITION = ("shared hurricane-force storms / the smaller of the two hubs' hurricane-force counts; "
                    "null when that count is 0")
SHARE_TS_DEFINITION = "shared TS-force storms / the smaller of the two hubs' TS-force counts; null when that count is 0"


class StormDataError(ValueError):
    """Invalid request to the storm-history functions (bad hub list)."""


class UnknownHubError(StormDataError):
    def __init__(self, unknown: list[str], known: list[str]):
        self.unknown = unknown
        super().__init__(f"Unknown hub id(s): {', '.join(unknown)}. Valid hub ids: {', '.join(known)}")


@lru_cache(maxsize=1)
def _data() -> dict[str, Any]:
    return json.loads(get_settings().storms_path.read_text(encoding="utf-8"))


def _hub_id(hub_id: str) -> str:
    hid = str(hub_id).strip().upper()
    hubs = _data()["hubs"]
    if hid not in hubs:
        raise UnknownHubError([str(hub_id)], sorted(hubs))
    return hid


def _rows(hid: str) -> list[dict[str, Any]]:
    """Fresh copies of a hub's storm rows (never references into the cache), newest first."""
    storms = _data()["storms"]
    rows = [{**r, "start": storms[r["storm_id"]]["start"], "wind_missing": r.get("wind_missing", False)}
            for r in _data()["hubs"][hid]["storms"]]
    rows.sort(key=lambda r: (r["start"], r["storm_id"]), reverse=True)
    return rows


def _counts(rows: list[dict[str, Any]]) -> dict[str, int]:
    return {"hurricane_force_count": sum(r["hurricane_force"] for r in rows),
            "ts_force_count": sum(r["ts_force"] for r in rows),
            "storms_within_radius": len(rows)}


def _basis() -> dict[str, Any]:
    m = _data()["meta"]
    return {"radius_km": m["radius_km"], "since_year": m["since_year"], "source": m["source"],
            "source_files": list(m["files"]), "as_of": m["as_of"], "informational_only": True}


def storm_history(hub_id: str) -> dict[str, Any]:
    """Storms that came within 100 km of the hub since 1950, newest first, with the hub's counts.

    hurricane_force_count / ts_force_count equal the snapshot counts used by the hurricane score;
    storms_within_radius also includes storms that were below 34 kt near the hub."""
    hid = _hub_id(hub_id)
    rows = _rows(hid)
    return {"hub_id": hid, **_counts(rows), **_basis(), "storms": rows}


def storm_tracks(hub_id: str) -> dict[str, Any]:
    """GeoJSON FeatureCollection of the simplified tracks (6-hourly best-track points) of the hub's storms.

    Coordinates are [lon, lat] (GeoJSON order); properties.winds_kt is parallel to the coordinates
    (None where HURDAT2 has no wind estimate). Same storms and order as storm_history."""
    hid = _hub_id(hub_id)
    storms = _data()["storms"]
    hub = _data()["hubs"][hid]
    features = []
    for r in _rows(hid):
        s = storms[r["storm_id"]]
        features.append({
            "type": "Feature", "id": r["storm_id"],
            "geometry": {"type": "LineString", "coordinates": [[lon, lat] for lat, lon, _ in s["track"]]},
            "properties": {"storm_id": r["storm_id"], "name": s["name"], "year": s["year"], "start": s["start"],
                           "end": s["end"], "peak_wind_kt": s["peak_wind_kt"],
                           "max_wind_kt_near_hub": r["max_wind_kt"], "category_near_hub": r["category"],
                           "min_distance_km": r["min_distance_km"], "hurricane_force": r["hurricane_force"],
                           "ts_force": r["ts_force"], "winds_kt": [w for *_, w in s["track"]]}})
    return {"type": "FeatureCollection", "hub_id": hid, "hub": {"lat": hub["lat"], "lon": hub["lon"]},
            "radius_km": _data()["meta"]["radius_km"], "features": features}


def _share(shared: int, a: int, b: int) -> float | None:
    return None if min(a, b) == 0 else round(shared / min(a, b), 3)


def shared_storms(hub_ids: list[str]) -> dict[str, Any]:
    """Pairwise shared-storm exposure for 2-6 hubs: how often two hubs were hit by the same storm.

    Pairs follow the input order (a, b for each a before b); every figure is symmetric in a and b."""
    if isinstance(hub_ids, str):
        raise StormDataError("hub_ids must be a list of hub ids, e.g. ['JAX', 'SAV']")
    ids = [str(h).strip().upper() for h in hub_ids]
    known = _data()["hubs"]
    unknown = [h for h in ids if h not in known]
    if unknown:
        raise UnknownHubError(unknown, sorted(known))
    dupes = sorted({h for h in ids if ids.count(h) > 1})
    if dupes:
        raise StormDataError(f"Duplicate hub id(s): {', '.join(dupes)}")
    if not MIN_SHARED_HUBS <= len(ids) <= MAX_SHARED_HUBS:
        raise StormDataError(f"Give {MIN_SHARED_HUBS} to {MAX_SHARED_HUBS} hub ids (got {len(ids)})")

    rows = {h: {r["storm_id"]: r for r in _rows(h)} for h in ids}
    counts = {h: _counts(list(rows[h].values())) for h in ids}
    pairs = []
    for a, b in combinations(ids, 2):
        ra, rb = rows[a], rows[b]
        ts_both = [sid for sid in ra if sid in rb and ra[sid]["ts_force"] and rb[sid]["ts_force"]]
        hu_both = [sid for sid in ts_both if ra[sid]["hurricane_force"] and rb[sid]["hurricane_force"]]
        ha, hb = counts[a]["hurricane_force_count"], counts[b]["hurricane_force_count"]
        ta, tb = counts[a]["ts_force_count"], counts[b]["ts_force_count"]
        pairs.append({
            "hubs": [a, b],
            "shared_hurricane_force": len(hu_both), "shared_ts_force": len(ts_both),
            "share": _share(len(hu_both), ha, hb), "share_denominator": min(ha, hb),
            "share_ts_force": _share(len(ts_both), ta, tb), "share_ts_force_denominator": min(ta, tb),
            "shared_storms": [  # TS-force at both hubs (includes the shared hurricane-force ones), newest first
                {"storm_id": sid, "name": ra[sid]["name"], "year": ra[sid]["year"], "start": ra[sid]["start"],
                 "hurricane_force_at_both": sid in hu_both,
                 "category_near": {a: ra[sid]["category"], b: rb[sid]["category"]},
                 "min_distance_km": {a: ra[sid]["min_distance_km"], b: rb[sid]["min_distance_km"]}}
                for sid in ts_both]})
    return {"hubs": ids, "counts": counts, **_basis(),
            "definitions": {"shared_hurricane_force": "storms hurricane-force (>= 64 kt) within 100 km of both hubs",
                            "shared_ts_force": "storms TS-force (>= 34 kt) within 100 km of both hubs; includes "
                                               "the shared hurricane-force storms",
                            "share": SHARE_DEFINITION, "share_ts_force": SHARE_TS_DEFINITION},
            "pairs": pairs}
