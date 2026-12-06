"""Strategic-lens service: loads hubs + indicator inputs from the database and
serves scored, ranked results. Results are cached per (data vintage, weights)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from functools import lru_cache

from sqlalchemy import func, select

from app.db import session_scope
from app.models import Hub, StrategicInput
from app.scoring.engine import HubResult, InputValue, RankEntry, Status, rank, rank_stability, score_hub
from app.scoring.methodology import WEIGHT_PRESETS, Hazard


@dataclass(frozen=True)
class HubInfo:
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
    nws_zone: str | None
    nws_county: str | None
    notes_en: str


@lru_cache
def hubs() -> dict[str, HubInfo]:
    with session_scope() as s:
        return {h.id: HubInfo(h.id, h.name_en, h.name_he, h.state, h.region, h.lat, h.lon, h.is_port, h.county_fips,
                              h.county, h.nws_zone, h.nws_county, h.notes_en)
                for h in s.scalars(select(Hub).order_by(Hub.id))}


def latest_as_of() -> date:
    with session_scope() as s:
        d = s.scalar(select(func.max(StrategicInput.data_as_of)))
    if d is None:
        raise RuntimeError("No strategic inputs in the database — run `python -m app.seed`")
    return d


@lru_cache(maxsize=4)
def inputs(as_of: date) -> dict[str, dict[str, InputValue]]:
    out: dict[str, dict[str, InputValue]] = {}
    with session_scope() as s:
        for r in s.scalars(select(StrategicInput).where(StrategicInput.data_as_of == as_of)):
            out.setdefault(r.hub_id, {})[r.indicator] = InputValue(r.value, Status(r.status))
    return out


def normalize_weights(weights: dict[Hazard, float]) -> dict[Hazard, float]:
    if any(w < 0 for w in weights.values()) or sum(weights.values()) <= 0:
        raise ValueError("weights must be ≥ 0 and not all zero")
    t = sum(weights.values())
    return {h: weights.get(h, 0.0) / t for h in Hazard}


@dataclass
class StrategicView:
    data_as_of: date
    weights: dict[Hazard, float]
    results: dict[str, HubResult]
    composite_rank: list[RankEntry]
    stability: dict[str, tuple[int, int]]

    def entry(self, hub_id: str) -> RankEntry | None:
        return next((e for e in self.composite_rank if e.hub_id == hub_id), None)


@lru_cache(maxsize=64)
def _view(as_of: date, wkey: tuple) -> StrategicView:
    w = dict(zip(Hazard, wkey, strict=True))
    res = {hid: score_hub(hid, inp, w) for hid, inp in inputs(as_of).items()}
    return StrategicView(as_of, w, res, rank({k: r.composite for k, r in res.items()}), rank_stability(res, w))


def strategic_view(preset: str | None = "default", custom: dict[Hazard, float] | None = None) -> StrategicView:
    w = normalize_weights(custom) if custom else WEIGHT_PRESETS[preset or "default"]
    return _view(latest_as_of(), tuple(round(w[h], 6) for h in Hazard))


def clear_caches() -> None:
    hubs.cache_clear()
    inputs.cache_clear()
    _view.cache_clear()
