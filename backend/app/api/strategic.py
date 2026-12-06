from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from app.auth import require_session
from app.scoring.engine import HazardScore
from app.scoring.methodology import (
    BY_HAZARD,
    METHODOLOGY_VERSION,
    WEIGHT_PRESETS,
    Hazard,
)
from app.services.strategic import StrategicView, hubs, strategic_view

from .schemas import (
    ContributionOut,
    HazardScoreOut,
    HubOut,
    HubStrategicOut,
    StrategicOut,
)

router = APIRouter(prefix="/api/strategic", tags=["strategic"], dependencies=[Depends(require_session)])
_IND = {i.key: i for h in Hazard for i in BY_HAZARD[h]}


def hazard_out(s: HazardScore, detail: bool) -> HazardScoreOut:
    contribs = None
    if detail:
        contribs = [ContributionOut(key=c.key, label_en=_IND[c.key].label_en, label_he=_IND[c.key].label_he,
                                    kind=c.kind.value, unit=_IND[c.key].unit,
                                    raw=None if c.raw is None else round(c.raw, 3), status=c.status.value,
                                    sub_score=None if c.sub_score is None else round(c.sub_score, 1),
                                    weight=c.weight, effective_weight=round(c.effective_weight, 3),
                                    source=_IND[c.key].source) for c in s.contributions]
    return HazardScoreOut(hazard=s.hazard.value, score=s.score, band=s.band, confidence=s.confidence, range=s.range,
                          coverage=s.coverage, caveats=[c.value for c in s.caveats], contributions=contribs)


def hub_out(view: StrategicView, hub_id: str, detail: bool) -> HubStrategicOut:
    h, r = hubs()[hub_id], view.results[hub_id]
    entry = view.entry(hub_id)
    return HubStrategicOut(
        hub=HubOut(id=h.id, name_en=h.name_en, name_he=h.name_he, state=h.state, region=h.region, lat=h.lat,
                   lon=h.lon, is_port=h.is_port, county=h.county),
        rank=entry.rank if entry else None, rank_p5_p95=view.stability.get(hub_id),
        tied_with=entry.tied_with if entry else [], composite=r.composite, composite_range=r.composite_range,
        composite_band=r.composite_band, composite_complete=r.complete,
        peak_hazard=r.peak_hazard.value if r.peak_hazard else None, peak_score=r.peak_score, peak_masked=r.peak_masked,
        hazards={k.value: hazard_out(v, detail) for k, v in r.hazards.items()})


def _view(preset: str, w: str | None) -> StrategicView:
    if preset not in WEIGHT_PRESETS:
        raise HTTPException(422, f"preset must be one of {sorted(WEIGHT_PRESETS)}")
    custom = None
    if w:  # "HUR:0.3,FLD:0.3,WIN:0.2,HEAT:0.1,COLD:0.1"
        try:
            custom = {Hazard(k): float(v) for k, v in (p.split(":") for p in w.split(","))}
            return strategic_view(custom=custom)
        except (ValueError, KeyError) as e:
            raise HTTPException(422, f"invalid weights: {e}") from e
    return strategic_view(preset)


def _envelope(view: StrategicView, items: list[HubStrategicOut]) -> StrategicOut:
    return StrategicOut(methodology_version=METHODOLOGY_VERSION, data_as_of=view.data_as_of.isoformat(),
                        weights={k.value: round(v, 4) for k, v in view.weights.items()}, hubs=items)


@router.get("", response_model=StrategicOut)
def all_hubs(preset: str = "default", weights: str | None = Query(None, description="HAZ:w,... custom weights")):
    view = _view(preset, weights)
    order = [e.hub_id for e in view.composite_rank]
    return _envelope(view, [hub_out(view, h, detail=False) for h in order])


@router.get("/{hub_id}", response_model=StrategicOut)
def one_hub(hub_id: str, preset: str = "default", weights: str | None = None):
    hub_id = hub_id.upper()
    if hub_id not in hubs():
        raise HTTPException(404, f"unknown hub {hub_id}")
    view = _view(preset, weights)
    return _envelope(view, [hub_out(view, hub_id, detail=True)])
