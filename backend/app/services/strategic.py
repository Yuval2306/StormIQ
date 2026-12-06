"""Strategic-lens service: loads hubs + indicator inputs and serves scored,
ranked results. Today inputs come from the frozen snapshot; the ingestion job
will switch this to Postgres without changing the API."""
from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date
from functools import lru_cache

from app.config import get_settings
from app.ingest.snapshot import load_snapshot
from app.scoring.engine import HubResult, InputValue, rank, rank_stability, score_hub
from app.scoring.methodology import WEIGHT_PRESETS, Hazard


@dataclass(frozen=True)
class Hub:
    id: str
    name_en: str
    name_he: str
    state: str
    region: str
    lat: float
    lon: float
    is_port: bool
    county_fips: str
    county: str
    notes_en: str


@lru_cache
def hubs() -> dict[str, Hub]:
    with open(get_settings().hubs_csv, encoding="utf-8") as f:
        return {r["id"]: Hub(r["id"], r["name_en"], r["name_he"], r["state"], r["region"], float(r["lat"]),
                             float(r["lon"]), r["is_port"] == "1", r["county_fips"], r["county"], r["notes_en"])
                for r in csv.DictReader(f)}


@lru_cache
def inputs() -> dict[str, dict[str, InputValue]]:
    s = get_settings()
    return load_snapshot(s.snapshot_path, date.fromisoformat(s.snapshot_as_of))


def normalize_weights(weights: dict[Hazard, float]) -> dict[Hazard, float]:
    if any(w < 0 for w in weights.values()) or sum(weights.values()) <= 0:
        raise ValueError("weights must be ≥ 0 and not all zero")
    t = sum(weights.values())
    return {h: weights.get(h, 0.0) / t for h in Hazard}


@dataclass
class StrategicView:
    weights: dict[Hazard, float]
    results: dict[str, HubResult]
    composite_rank: list
    stability: dict[str, tuple[int, int]]


def _key(weights: dict[Hazard, float]) -> tuple:
    return tuple(round(weights[h], 6) for h in Hazard)


@lru_cache(maxsize=64)
def _view(wkey: tuple) -> StrategicView:
    w = dict(zip(Hazard, wkey))
    res = {hid: score_hub(hid, inp, w) for hid, inp in inputs().items()}
    return StrategicView(w, res, rank({k: r.composite for k, r in res.items()}), rank_stability(res, w))


def strategic_view(preset: str | None = "default", custom: dict[Hazard, float] | None = None) -> StrategicView:
    w = normalize_weights(custom) if custom else WEIGHT_PRESETS[preset or "default"]
    return _view(_key(w))
