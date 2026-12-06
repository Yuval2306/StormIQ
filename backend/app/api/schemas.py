"""Public response models (the contract shared with the frontend via OpenAPI
and with the agent's tools). Bump SCHEMA_VERSION on any breaking change."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict

SCHEMA_VERSION = "1"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class HubOut(Strict):
    id: str
    name_en: str
    name_he: str
    state: str
    region: str
    lat: float
    lon: float
    is_port: bool
    county: str


class ContributionOut(Strict):
    key: str
    label_en: str
    label_he: str
    kind: str
    unit: str
    raw: float | None
    status: str
    sub_score: float | None
    weight: float
    effective_weight: float
    source: str


class HazardScoreOut(Strict):
    hazard: str
    score: float | None
    band: str | None
    confidence: str
    range: tuple[float, float] | None
    coverage: float
    caveats: list[str]
    contributions: list[ContributionOut] | None = None


class HubStrategicOut(Strict):
    hub: HubOut
    rank: int | None
    rank_p5_p95: tuple[int, int] | None
    tied_with: list[str]
    composite: float | None
    composite_range: tuple[float, float] | None
    composite_band: str | None
    composite_complete: bool
    peak_hazard: str | None
    peak_score: float | None
    peak_masked: bool
    hazards: dict[str, HazardScoreOut]


class StrategicOut(Strict):
    schema_version: str = SCHEMA_VERSION
    methodology_version: str
    data_as_of: str
    weights: dict[str, float]
    hubs: list[HubStrategicOut]
