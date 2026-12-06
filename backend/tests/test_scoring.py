"""Scoring engine tests: golden hand-computed scores on the frozen snapshot plus
methodology invariants. Golden values are recomputed here with explicit
arithmetic from the raw snapshot, independently of the engine's code path."""
import json
from datetime import date
from pathlib import Path

import pytest

from app.ingest.snapshot import load_snapshot
from app.scoring.engine import (
    InputValue,
    Status,
    rank,
    rank_stability,
    score_hazard,
    score_hub,
)
from app.scoring.methodology import BY_HAZARD, INDICATORS, WEIGHT_PRESETS, Hazard, band

SNAP = Path(__file__).parents[1] / "data/snapshots/hubs_probe_2026-12-06.json"
AS_OF = date(2026, 12, 6)
RAW = json.loads(SNAP.read_text(encoding="utf-8"))
INPUTS = load_snapshot(SNAP, AS_OF)
FEMA_YEARS = (AS_OF - date(1990, 1, 1)).days / 365.25
W = WEIGHT_PRESETS["default"]


def clamp(x: float) -> float:
    return max(0.0, min(100.0, x))


# ---------- golden scores (hand arithmetic) ----------

def test_golden_buffalo_winter():
    g, n, f = RAW["BUF"]["ghcn"], RAW["BUF"]["nri"], RAW["BUF"]["fema_decl_since1990"]
    expected = (0.25 * clamp(g["snow_days_ge6"] / 4 * 100)
                + 0.15 * clamp(g["snow_days_ge2"] / 15 * 100)
                + 0.25 * clamp(g["snow_annual_in"] / 120 * 100)
                + 0.20 * clamp(n["ISTM_AFREQ"] / 2 * 100)
                + 0.15 * clamp(f["WIN"] / FEMA_YEARS * 10 / 3 * 100))
    s = score_hazard(Hazard.WIN, INPUTS["BUF"])
    assert s.score == pytest.approx(expected, abs=0.05)
    assert s.band == "high"


def test_golden_miami_hurricane():
    h, n, f = RAW["MIA"], RAW["MIA"]["nri"], RAW["MIA"]["fema_decl_since1990"]
    expected = (0.40 * clamp(h["hurricanes_100km_since1950"] / 76 * 10 / 2 * 100)
                + 0.20 * clamp(h["trop_storms_100km_since1950"] / 76 * 10 / 6 * 100)
                + 0.15 * clamp(f["HUR"] / FEMA_YEARS * 10 / 5 * 100)
                + 0.25 * n["HRCN_ALR_NPCTL"])
    s = score_hazard(Hazard.HUR, INPUTS["MIA"])
    assert s.score == pytest.approx(expected, abs=0.05)


def test_golden_phoenix_heat():
    g = RAW["PHX"]["ghcn"]
    expected = 0.6 * clamp(g["days_ge100"] / 120 * 100) + 0.4 * clamp(g["days_ge95"] / 180 * 100)
    s = score_hazard(Hazard.HEAT, INPUTS["PHX"])
    assert s.score == pytest.approx(expected, abs=0.05)
    assert s.confidence == "high"


# ---------- invariants ----------

def test_weights_sum_to_one():
    for h in Hazard:
        assert sum(i.weight for i in BY_HAZARD[h]) == pytest.approx(1)
    for w in WEIGHT_PRESETS.values():
        assert sum(w.values()) == pytest.approx(1)


def test_score_independent_of_hub_set():
    """Absolute anchors: a hub's score must not depend on which other hubs exist."""
    alone = score_hub("HOU", INPUTS["HOU"], W)
    with_all = {k: score_hub(k, v, W) for k, v in INPUTS.items()}["HOU"]
    assert alone.composite == with_all.composite


def test_monotonic_in_each_indicator():
    base = INPUTS["DFW"]
    for ind in INDICATORS:
        v = base[ind.key]
        if v.value is None or v.status == Status.NA:
            continue
        bumped = dict(base)
        bumped[ind.key] = InputValue(v.value + (ind.hi - ind.lo) * 0.1, v.status)
        assert score_hazard(ind.hazard, bumped).score >= score_hazard(ind.hazard, base).score, ind.key


def test_not_applicable_does_not_reduce_coverage_but_missing_does():
    inputs = dict(INPUTS["DEN"])  # inland: coastal flood is NA
    assert inputs["nri_cfld_alr_pctl"].status == Status.NA
    assert score_hazard(Hazard.FLD, inputs).coverage == 1.0
    inputs["rain_days_ge2in"] = InputValue(None, Status.MISSING)
    s = score_hazard(Hazard.FLD, inputs)
    assert s.coverage == pytest.approx(0.55 / 0.85, abs=0.01)  # CFLD (0.15) is NA, rain (0.30) missing
    assert "MISSING_INPUT" in s.caveats


def test_insufficient_coverage_returns_no_score():
    inputs = {k: InputValue(None, Status.MISSING) for k in INPUTS["DEN"]}
    s = score_hazard(Hazard.HEAT, inputs)
    assert s.score is None and s.confidence == "insufficient"


def test_inferred_snow_caps_confidence():
    s = score_hazard(Hazard.WIN, INPUTS["MIA"])
    assert "SNOW_INFERRED_FROM_TEMPERATURE" in s.caveats and s.confidence != "high"


def test_partial_station_caveat():
    for hub in ("ATL", "SEA", "JAX", "LRD"):
        assert "PARTIAL_STATION" in score_hazard(Hazard.WIN, INPUTS[hub]).caveats, hub


def test_range_contains_score():
    for hub, inp in INPUTS.items():
        for h in Hazard:
            s = score_hazard(h, inp)
            if s.score is not None:
                assert s.range[0] <= s.score <= s.range[1], (hub, h)


def test_ties_and_order():
    r = rank({"A": 50.0, "B": 48.0, "C": 40.0})
    assert [e.hub_id for e in r] == ["A", "B", "C"]
    assert r[0].tied_with == ["B"] and r[2].tied_with == []


def test_stability_is_deterministic():
    res = {k: score_hub(k, v, W) for k, v in INPUTS.items()}
    assert rank_stability(res, W, samples=200) == rank_stability(res, W, samples=200)


def test_bands():
    assert band(0) == "very_low" and band(19.9) == "very_low" and band(20) == "low"
    assert band(80) == "very_high" and band(100) == "very_high" and band(None) is None


def test_every_hub_scored_on_every_hazard():
    for hub, inp in INPUTS.items():
        for h in Hazard:
            assert score_hazard(h, inp).score is not None, (hub, h)


def test_missing_input_widens_range_to_full_plausible_span():
    inputs = dict(INPUTS["HOU"])
    full = score_hazard(Hazard.FLD, inputs)
    inputs["rain_days_ge2in"] = InputValue(None, Status.MISSING)  # HOU's strongest flood signal
    s = score_hazard(Hazard.FLD, inputs)
    assert s.range[1] >= full.score  # the true value stays inside the reported range
    assert s.confidence != "high"


def test_unscored_hazard_widens_composite_range():
    inputs = {k: (InputValue(None, Status.MISSING) if k.startswith(("hu_", "ts_")) or k in ("fema_hur_dr", "nri_hrcn_alr_pctl") else v) for k, v in INPUTS["MIA"].items()}
    r = score_hub("MIA", inputs, W)
    assert not r.complete and r.composite_range[1] >= score_hub("MIA", INPUTS["MIA"], W).composite


def test_peak_hazard_not_hidden_by_composite():
    r = score_hub("MIA", INPUTS["MIA"], W)
    assert r.peak_hazard == Hazard.HUR and r.peak_masked  # HUR 'high' vs composite 'moderate'
    assert r.hazards[Hazard.HUR].band == "high" and r.composite_band == "moderate"
