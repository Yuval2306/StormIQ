"""Deterministic strategic-risk scoring engine. Pure functions, no I/O.

Input per hub: {indicator_key: InputValue}. Output: per-hazard scores with
band, confidence, uncertainty range, contributions and caveat codes, plus a
weighted composite and rankings with tie detection.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from enum import StrEnum

from .methodology import (
    BY_HAZARD,
    COMPOSITE_P,
    DISAGREEMENT_POINTS,
    HIGH_COVERAGE,
    MEDIUM_COVERAGE,
    MIN_COVERAGE,
    MIN_CROSS_CHECK_WEIGHT,
    TIE_TOLERANCE,
    Hazard,
    Indicator,
    Kind,
    band,
)


class Status(StrEnum):
    OK = "ok"                # measured / published value
    PARTIAL = "partial"      # measured, but from a station below the full completeness rule
    INFERRED = "inferred"    # structural zero inferred from other evidence (e.g. no snow in a frost-free climate)
    NA = "not_applicable"    # hazard component does not exist here (e.g. coastal flood inland)
    MISSING = "missing"      # should exist but we have no usable value


@dataclass(frozen=True)
class InputValue:
    value: float | None
    status: Status = Status.OK

    @staticmethod
    def ok(v: float | None) -> InputValue:
        return InputValue(v, Status.OK) if v is not None else InputValue(None, Status.MISSING)


class Caveat(StrEnum):
    LOW_CONFIDENCE = "LOW_CONFIDENCE"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    PARTIAL_STATION = "PARTIAL_STATION"
    SNOW_INFERRED_FROM_TEMPERATURE = "SNOW_INFERRED_FROM_TEMPERATURE"
    COUNTY_LEVEL_INPUT = "COUNTY_LEVEL_INPUT"
    SOURCE_DISAGREEMENT = "SOURCE_DISAGREEMENT"
    MISSING_INPUT = "MISSING_INPUT"


@dataclass
class Contribution:
    key: str
    raw: float | None
    status: Status
    sub_score: float | None
    weight: float            # nominal within-hazard weight
    effective_weight: float  # after renormalising over available inputs
    kind: Kind
    cross_check: bool = True


@dataclass
class HazardScore:
    hazard: Hazard
    score: float | None
    band: str | None
    confidence: str          # high | medium | low | insufficient
    range: tuple[float, float] | None
    coverage: float
    disagreement: float | None
    contributions: list[Contribution]
    caveats: list[Caveat] = field(default_factory=list)


def linear(v: float, ind: Indicator) -> float:
    return max(0.0, min(100.0, 100.0 * (v - ind.lo) / (ind.hi - ind.lo)))


def _wmean(cs: list[Contribution]) -> float:
    """Weighted mean of sub-scores (nominal weights) over contributions that have one."""
    items = [(c.weight, c.sub_score) for c in cs if c.sub_score is not None]
    return sum(w * s for w, s in items) / sum(w for w, _ in items)


def score_hazard(hazard: Hazard, inputs: dict[str, InputValue]) -> HazardScore:
    contribs: list[Contribution] = []
    for ind in BY_HAZARD[hazard]:
        iv = inputs.get(ind.key, InputValue(None, Status.MISSING))
        sub = linear(iv.value, ind) if iv.value is not None and iv.status != Status.NA else None
        contribs.append(Contribution(ind.key, iv.value, iv.status, sub, ind.weight, 0.0, ind.kind, ind.cross_check))

    applicable = [c for c in contribs if c.status != Status.NA]
    avail = [c for c in applicable if c.sub_score is not None]
    w_app = sum(c.weight for c in applicable)
    w_av = sum(c.weight for c in avail)
    coverage = w_av / w_app if w_app else 0.0
    caveats: list[Caveat] = []
    if any(c.status == Status.MISSING for c in applicable):
        caveats.append(Caveat.MISSING_INPUT)

    if not avail or coverage < MIN_COVERAGE:
        caveats.append(Caveat.INSUFFICIENT_DATA)
        return HazardScore(hazard, None, None, "insufficient", None, round(coverage, 2), None, contribs, caveats)

    for c in avail:
        c.effective_weight = c.weight / w_av
    score = _wmean(avail)

    # Uncertainty: leave-one-indicator-out range (how much any single source moves the score)
    loo = [score]
    for j in range(len(avail)):
        rest = avail[:j] + avail[j + 1:]
        if rest:
            loo.append(_wmean(rest))
    # Missing inputs widen the range to everything they could plausibly be (0..100),
    # so a gap can never silently make a hub look safer than the evidence allows.
    missing = [c for c in applicable if c.status == Status.MISSING]
    if missing:
        known = sum(c.weight * (c.sub_score or 0.0) for c in avail)
        w_miss = sum(c.weight for c in missing)
        loo += [known / w_app, (known + 100 * w_miss) / w_app]

    # Confidence
    level = 2 if coverage >= HIGH_COVERAGE else 1 if coverage >= MEDIUM_COVERAGE else 0
    if any(c.status == Status.PARTIAL for c in avail):
        level = min(level, 1)
        caveats.append(Caveat.PARTIAL_STATION)
    if any(c.status == Status.INFERRED for c in avail):
        level = min(level, 1)
        caveats.append(Caveat.SNOW_INFERRED_FROM_TEMPERATURE)
    obs = [c for c in avail if c.kind == Kind.OBSERVED]
    other = [c for c in avail if c.kind != Kind.OBSERVED and c.cross_check]
    disagreement = None
    # A cross-check needs enough independent weight to be meaningful
    if obs and other and sum(c.effective_weight for c in other) >= MIN_CROSS_CHECK_WEIGHT:
        disagreement = abs(_wmean(obs) - _wmean(other))
        if disagreement > DISAGREEMENT_POINTS:
            level -= 1
            caveats.append(Caveat.SOURCE_DISAGREEMENT)
    # Flag when most of the score itself comes from county-level (modeled/administrative) inputs
    county_part = sum(c.effective_weight * (c.sub_score or 0.0) for c in avail if c.kind != Kind.OBSERVED)
    if score >= 20 and county_part / score > 0.5:
        caveats.append(Caveat.COUNTY_LEVEL_INPUT)
    confidence = ("low", "medium", "high")[max(0, level)]
    if confidence == "low":
        caveats.append(Caveat.LOW_CONFIDENCE)

    return HazardScore(
        hazard, round(score, 1), band(score), confidence, (round(min(loo), 1), round(max(loo), 1)),
        round(coverage, 2), None if disagreement is None else round(disagreement, 1), contribs, caveats,
    )


def composite(scores: dict[Hazard, HazardScore], weights: dict[Hazard, float], p: float = COMPOSITE_P,
              use: str = "score") -> float | None:
    """Weighted power mean over hazards with a score. use='lo'/'hi' composes range bounds."""
    items = []
    for h, w in weights.items():
        hs = scores.get(h)
        if w <= 0:
            continue
        if hs is None or hs.score is None:
            if use != "score":  # an unscored hazard could be anywhere in 0..100
                items.append((w, 0.0 if use == "lo" else 100.0))
            continue
        v = hs.score if use == "score" or hs.range is None else hs.range[0 if use == "lo" else 1]
        items.append((w, v))
    if not items:
        return None
    tw = sum(w for w, _ in items)
    return round((sum(w * v ** p for w, v in items) / tw) ** (1 / p), 1)


@dataclass
class HubResult:
    hub_id: str
    hazards: dict[Hazard, HazardScore]
    composite: float | None
    composite_range: tuple[float, float] | None
    composite_band: str | None
    complete: bool                  # every hazard has a score
    peak_hazard: Hazard | None      # the single highest hazard
    peak_score: float | None
    peak_masked: bool               # a High/Very High hazard sits under a lower composite band


_BAND_ORDER = ["very_low", "low", "moderate", "high", "very_high"]


def score_hub(hub_id: str, inputs: dict[str, InputValue], weights: dict[Hazard, float]) -> HubResult:
    hz = {h: score_hazard(h, inputs) for h in Hazard}
    c = composite(hz, weights)
    lo, hi = composite(hz, weights, use="lo"), composite(hz, weights, use="hi")
    rng = (lo, hi) if lo is not None and hi is not None else None
    scored = [(s.score, h) for h, s in hz.items() if s.score is not None]
    peak_score, peak = max(scored) if scored else (None, None)
    cb, pb = band(c), band(peak_score)
    # Flag only significant single-hazard risk (High or Very High) that the composite understates
    masked = (cb is not None and pb is not None and _BAND_ORDER.index(pb) >= _BAND_ORDER.index("high")
              and _BAND_ORDER.index(pb) > _BAND_ORDER.index(cb))
    return HubResult(hub_id, hz, c, rng, cb, len(scored) == len(hz), peak, peak_score, masked)


@dataclass
class RankEntry:
    rank: int
    hub_id: str
    score: float
    tied_with: list[str]


def rank(values: dict[str, float | None]) -> list[RankEntry]:
    """Descending rank; hubs within TIE_TOLERANCE points are reported as tied.
    Ties never change the order (stable by score, then hub id)."""
    present = sorted(((v, k) for k, v in values.items() if v is not None), key=lambda x: (-x[0], x[1]))
    out = []
    for i, (v, k) in enumerate(present):
        tied = [k2 for v2, k2 in present if k2 != k and abs(v2 - v) < TIE_TOLERANCE]
        out.append(RankEntry(i + 1, k, v, tied))
    return out


def rank_stability(results: dict[str, HubResult], weights: dict[Hazard, float], samples: int = 2000,
                   concentration: float = 20.0, seed: int = 7) -> dict[str, tuple[int, int]]:
    """5th–95th percentile rank of each hub when hazard weights are perturbed
    (Dirichlet around the chosen weights). Seeded, therefore deterministic."""
    rnd = random.Random(seed)
    ranks: dict[str, list[int]] = {h: [] for h in results}
    for _ in range(samples):
        g = {k: rnd.gammavariate(concentration * w, 1) if w > 0 else 0.0 for k, w in weights.items()}
        t = sum(g.values())
        w = {k: v / t for k, v in g.items()}
        comp = {h: c for h, r in results.items() if (c := composite(r.hazards, w)) is not None}
        order = sorted(comp, key=lambda h: (-comp[h], h))
        for i, h in enumerate(order):
            ranks[h].append(i + 1)
    out = {}
    for h, r in ranks.items():
        if r:
            r.sort()
            out[h] = (r[int(0.05 * (len(r) - 1))], r[int(0.95 * (len(r) - 1))])
    return out
