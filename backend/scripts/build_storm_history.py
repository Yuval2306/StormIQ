"""Build the per-hub storm history used for drill-down and shared-storm exposure (dev tool).

Writes data/snapshots/storms_100km_2026-12-06.json: for every hub, each HURDAT2 storm whose
track came within 100 km since 1950, plus a simplified 6-hourly track for each of those storms.

The HURDAT2 source, file selection, parsing, 10 km track densification, haversine distance and the
>= 64 kt / >= 34 kt wind thresholds are copied verbatim from research/probes/hubs_probe2.py
(`get`, `km`, `hurdat`, `densify`, `hurdat_counts`), which produced the snapshot counts. The build
refuses to write the file unless the per-hub counts reproduce the snapshot exactly
(`hurricanes_100km_since1950`, `trop_storms_100km_since1950`, and the 150 km `hu_ids`).

Informational only: nothing here feeds a score.

    uv run python scripts/build_storm_history.py [--out PATH]
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import time
import urllib.request
from itertools import pairwise
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
SNAPSHOT = BACKEND_DIR / "data/snapshots/hubs_probe_2026-12-06.json"
OUT = BACKEND_DIR / "data/snapshots/storms_100km_2026-12-06.json"

HURDAT_INDEX = "https://www.nhc.noaa.gov/data/hurdat/"
HURDAT_FILES = (r'href="(hurdat2-1851[^"]+\.txt)"',      # Atlantic
                r'href="(hurdat2-nepac[^"]+\.txt)"')     # NE + central Pacific
UA = {"User-Agent": "StormIQ-research/0.1"}
SINCE_YEAR = 1950
RADIUS_KM = 100
HU_KT, TS_KT = 64, 34                                     # hurricane force / tropical-storm force
SYNOPTIC = {"0000", "0600", "1200", "1800"}


# ---- copied from research/probes/hubs_probe2.py (do not change: the snapshot counts depend on it) ----
def get(url: str, accept: str = "application/json", raw: bool = False, tries: int = 3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={**UA, "Accept": accept})
            with urllib.request.urlopen(req, timeout=120) as r:
                b = r.read()
                return b if raw else json.loads(b)
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(2 * (i + 1))


def km(a: float, b: float, c: float, d: float) -> float:
    p = math.pi / 180
    h = math.sin((c - a) * p / 2) ** 2 + math.cos(a * p) * math.cos(c * p) * math.sin((d - b) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def densify(tracks: list[tuple]) -> list[tuple]:
    """Interpolate every ~10 km between consecutive points of the same storm (lat, lon and wind linearly)."""
    pts = []
    for a, b in pairwise(tracks):  # probe: zip(tracks, tracks[1:])
        if a[0] != b[0]:
            continue
        d = km(a[4], a[5], b[4], b[5])
        n = max(1, int(d // 10))
        for i in range(n + 1):
            f = i / n
            pts.append((a[0], a[4] + (b[4] - a[4]) * f, a[5] + (b[5] - a[5]) * f, a[3] + (b[3] - a[3]) * f))
    return pts


def in_box(hlat: float, hlon: float, la: float, lo: float) -> bool:
    return not (abs(la - hlat) > 2 or abs(lo - hlon) > 2.5)  # probe's cheap pre-filter before haversine
# ---- end of copied definitions ----


def download() -> tuple[list[str], list[str]]:
    """Same file choice as the probe: the lexicographically last matching name on the NHC index."""
    index = get(HURDAT_INDEX, "text/html", raw=True).decode()
    names, texts = [], []
    for pat in HURDAT_FILES:
        name = max(re.findall(pat, index))  # probe: sorted(set(...))[-1]
        names.append(name)
        texts.append(get(HURDAT_INDEX + name, "text/plain", raw=True).decode())
    return names, texts


def parse(texts: list[str]) -> tuple[list[tuple], dict[str, dict]]:
    """Returns the probe's `tracks` list unchanged — (sid, year, status, wind, lat, lon) for every point
    from 1950 on, in file order — plus per-storm name and 6-hourly points for the map layer."""
    tracks: list[tuple] = []
    meta: dict[str, dict] = {}
    for txt in texts:
        sid = None
        for line in txt.splitlines():
            parts = [p.strip() for p in line.split(",")]
            if re.match(r"^(AL|EP|CP)\d{6}$", parts[0]):
                sid = parts[0]
                meta[sid] = {"name": parts[1], "points": []}
                continue
            yr = int(parts[0][:4])
            if yr < SINCE_YEAR:
                continue
            la = float(parts[4][:-1]) * (1 if parts[4][-1] == "N" else -1)
            lo = float(parts[5][:-1]) * (-1 if parts[5][-1] == "W" else 1)
            tracks.append((sid, yr, parts[3], int(parts[6]), la, lo))
            meta[sid]["points"].append((parts[0], parts[1], int(parts[6]), la, lo))
    return tracks, meta


def category(wind_kt: int) -> str:
    """Saffir-Simpson category at a whole-knot wind. TD = below tropical-storm force (< 34 kt)."""
    for lo, cat in ((137, "CAT5"), (113, "CAT4"), (96, "CAT3"), (83, "CAT2"), (64, "CAT1"), (34, "TS")):
        if wind_kt >= lo:
            return cat
    return "TD"


def hub_storms(lat: float, lon: float, dense: list[tuple], known: list[bool], radius: float) -> dict[str, dict]:
    """Per storm within `radius` km: closest densified point and max interpolated wind within the radius.
    hurricane_force / ts_force are exactly the probe's rule (any point within the radius at >= 64 / >= 34 kt).
    `known[i]` is False where dense[i] was interpolated from a missing (-99) HURDAT2 wind: the probe counts such
    points as-is (kept for reproducibility), but they are left out of the displayed max wind."""
    out: dict[str, dict] = {}
    for (sid, la, lo, wind), ok in zip(dense, known, strict=True):
        if not in_box(lat, lon, la, lo):
            continue
        d = km(lat, lon, la, lo)
        if d > radius:
            continue
        s = out.setdefault(sid, {"d": d, "w": None, "missing": False, "hu": False, "ts": False})
        s["d"] = min(s["d"], d)
        if ok:
            s["w"] = wind if s["w"] is None else max(s["w"], wind)
        s["missing"] |= not ok
        s["hu"] |= wind >= HU_KT
        s["ts"] |= wind >= TS_KT
    return out


def build(snapshot: dict, names: list[str], tracks: list[tuple], meta: dict[str, dict]) -> tuple[dict, list[str]]:
    dense = densify(tracks)
    # same geometry, wind NaN where an endpoint wind is missing (-99) -> marks interpolations we can't display
    known = [not math.isnan(w) for *_, w in densify([(*t[:3], t[3] if t[3] >= 0 else math.nan, *t[4:]) for t in tracks])]
    hubs_out: dict[str, dict] = {}
    touched: set[str] = set()
    problems: list[str] = []
    for hid, h in snapshot.items():
        near = hub_storms(h["lat"], h["lon"], dense, known, RADIUS_KM)
        hu = sum(s["hu"] for s in near.values())
        ts = sum(s["ts"] for s in near.values())
        if (hu, ts) != (h["hurricanes_100km_since1950"], h["trop_storms_100km_since1950"]):
            problems.append(f"{hid}: 100 km counts {hu}/{ts} != snapshot "
                            f"{h['hurricanes_100km_since1950']}/{h['trop_storms_100km_since1950']}")
        hu150 = sorted(sid for sid, s in hub_storms(h["lat"], h["lon"], dense, known, 150).items() if s["hu"])
        if hu150 != h["hu_ids"]:
            problems.append(f"{hid}: 150 km hu_ids differ: +{sorted(set(hu150) - set(h['hu_ids']))} "
                            f"-{sorted(set(h['hu_ids']) - set(hu150))}")
        storms = []
        for sid, s in near.items():
            # whole knots; floor keeps max_wind_kt >= 64 <=> hurricane_force (and >= 34 <=> ts_force)
            wind = None if s["w"] is None else math.floor(s["w"] + 1e-9)
            row = {"storm_id": sid, "name": meta[sid]["name"], "year": int(sid[-4:]),
                   "min_distance_km": round(s["d"], 1), "max_wind_kt": wind,
                   "category": None if wind is None else category(wind),
                   "hurricane_force": s["hu"], "ts_force": s["ts"]}
            if s["missing"]:
                row["wind_missing"] = True  # part of the in-radius track has no HURDAT2 wind estimate
            elif (wind >= HU_KT, wind >= TS_KT) != (s["hu"], s["ts"]):
                problems.append(f"{hid} {sid}: max wind {wind} inconsistent with flags")
            storms.append(row)
            touched.add(sid)
        storms.sort(key=lambda x: (-x["year"], x["storm_id"]))
        hubs_out[hid] = {"lat": h["lat"], "lon": h["lon"], "hurricane_force_count": hu, "ts_force_count": ts,
                         "storms": storms}

    storms_out = {}
    for sid in sorted(touched):
        pts = meta[sid]["points"]
        six = [p for p in pts if p[1] in SYNOPTIC]
        storms_out[sid] = {
            "name": meta[sid]["name"], "year": int(sid[-4:]),
            "start": f"{pts[0][0][:4]}-{pts[0][0][4:6]}-{pts[0][0][6:]}",
            "end": f"{pts[-1][0][:4]}-{pts[-1][0][4:6]}-{pts[-1][0][6:]}",
            "peak_wind_kt": max(p[2] for p in pts),
            # [lat, lon, wind_kt] at 00/06/12/18 UTC; wind None where HURDAT2 has no estimate (-99)
            "track": [[round(p[3], 2), round(p[4], 2), p[2] if p[2] >= 0 else None] for p in six]}

    doc = {
        "meta": {
            "description": "HURDAT2 storms whose track came within radius_km of each hub since since_year. "
                           "Informational only; does not feed any score.",
            "source": "NOAA NHC HURDAT2", "index_url": HURDAT_INDEX, "files": names,
            "as_of": "2026-12-06", "since_year": SINCE_YEAR, "radius_km": RADIUS_KM,
            "hurricane_force_kt": HU_KT, "ts_force_kt": TS_KT, "densify_step_km": 10,
            "method": "Best-track points linearly interpolated every ~10 km (position and wind). A storm is within "
                      "the radius if any interpolated point is; hurricane_force / ts_force = some point within the "
                      "radius has wind >= 64 / >= 34 kt (any status). max_wind_kt = max interpolated wind within "
                      "the radius, floored to whole knots; category = Saffir-Simpson at that wind (TD = < 34 kt). "
                      "Points interpolated from a missing (-99) HURDAT2 wind still count (as in the probe) but are "
                      "left out of max_wind_kt, and the row gets wind_missing: true (null wind if nothing is left). "
                      "Reproduces hurricanes_100km_since1950 / trop_storms_100km_since1950 in the hub snapshot.",
            "generator": "backend/scripts/build_storm_history.py",
        },
        "hubs": hubs_out,
        "storms": storms_out,
    }
    return doc, problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    names, texts = download()
    print("HURDAT2 files:", names)
    tracks, meta = parse(texts)
    print("track points since 1950:", len(tracks))
    doc, problems = build(snapshot, names, tracks, meta)
    if problems:
        print("NOT WRITTEN - counts do not reproduce the snapshot:", *problems, sep="\n  ")
        return 1
    args.out.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    n = sum(len(h["storms"]) for h in doc["hubs"].values())
    print(f"wrote {args.out} ({args.out.stat().st_size / 1024:.0f} KiB): {len(doc['storms'])} storms, "
          f"{n} hub-storm rows; all 40 hubs reproduce the snapshot counts")
    return 0


if __name__ == "__main__":
    sys.exit(main())
