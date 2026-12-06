"""Strategic risk methodology v1 — the single source of truth for indicators,
anchors and weights. Any change here is a methodology version bump and must be
recorded in docs/risk-scoring.md §9 (revision log) with its *mechanism*, never
"to make the ranking look right".

Scale rule: every indicator maps linearly from a fixed lower anchor (score 0)
to a fixed upper anchor (score 100), clamped. Anchors come from external
references (national distributions, physical meaning), never from the hubs in
our set — so a hub's score does not change when hubs are added or removed.
"""
from dataclasses import dataclass
from enum import StrEnum

METHODOLOGY_VERSION = "1.0.0"


class Hazard(StrEnum):
    HUR = "HUR"    # hurricane / tropical cyclone wind
    FLD = "FLD"    # flooding (rain-driven, inland and coastal)
    WIN = "WIN"    # winter weather (snow, ice)
    HEAT = "HEAT"  # extreme heat
    COLD = "COLD"  # extreme cold


class Kind(StrEnum):
    OBSERVED = "observed"      # point measurements at the nearest qualified station / track data
    MODELED = "modeled"        # FEMA National Risk Index, county level
    ADMIN = "administrative"   # FEMA major-disaster declarations, county level


@dataclass(frozen=True)
class Indicator:
    key: str
    hazard: Hazard
    weight: float          # within-hazard weight; weights of a hazard sum to 1
    lo: float              # raw value that maps to 0
    hi: float              # raw value that maps to 100
    kind: Kind
    unit: str
    label_en: str
    label_he: str
    anchor_rationale: str
    source: str
    # False when the indicator measures a different phenomenon from the hazard's
    # observed indicators (ice vs snow), so a gap is not evidence of data error.
    cross_check: bool = True


I = Indicator
INDICATORS: tuple[Indicator, ...] = (
    # ---- Hurricane -------------------------------------------------------------
    I("hu_passes_100km", Hazard.HUR, 0.40, 0, 2, Kind.OBSERVED, "per decade",
      "Hurricane-force passes within 100 km", "מעברי סופה בעוצמת הוריקן עד 100 ק\"מ",
      "(judgment, unverified) 2/decade ≈ the most hurricane-exposed US mainland coasts (one passage every ~5 years)",
      "NOAA NHC HURDAT2 1950–2025"),
    I("ts_passes_100km", Hazard.HUR, 0.20, 0, 6, Kind.OBSERVED, "per decade",
      "Tropical-storm-force passes within 100 km", "מעברי סערה טרופית עד 100 ק\"מ",
      "(judgment, unverified) 6/decade ≈ a tropical-storm-force passage every ~1.7 years, typical of the most exposed coasts",
      "NOAA NHC HURDAT2 1950–2025"),
    I("fema_hur_dr", Hazard.HUR, 0.15, 0, 5, Kind.ADMIN, "per decade",
      "FEMA hurricane major-disaster declarations", "הכרזות אסון פדרליות — הוריקן",
      "(judgment, unverified) 5/decade = a hurricane major disaster every 2 years",
      "OpenFEMA Disaster Declarations (DR) since 1990"),
    I("nri_hrcn_alr_pctl", Hazard.HUR, 0.25, 0, 100, Kind.MODELED, "national percentile",
      "NRI hurricane loss-rate percentile", "אחוזון שיעור נזק להוריקן (NRI)",
      "Already a national percentile across all US counties",
      "FEMA National Risk Index (Dec 2025)"),
    # ---- Flood -----------------------------------------------------------------
    I("rain_days_ge2in", Hazard.FLD, 0.30, 0, 8, Kind.OBSERVED, "days/yr",
      "Heavy-rain days (≥ 2 in / 51 mm)", "ימי גשם כבד (≥ 51 מ\"מ)",
      "(judgment, unverified) 8/yr ≈ the wettest US Gulf Coast climates",
      "NOAA NCEI GHCN-Daily 1995–2024"),
    I("rain_max_1day_in", Hazard.FLD, 0.15, 1, 6, Kind.OBSERVED, "in",
      "Typical yearly maximum 1-day rain", "שיא גשם יומי שנתי טיפוסי",
      "(judgment, unverified) 1 in = arid West (no flood signal); 6 in ≈ wettest Gulf Coast climates",
      "NOAA NCEI GHCN-Daily 1995–2024"),
    I("nri_ifld_alr_pctl", Hazard.FLD, 0.20, 0, 100, Kind.MODELED, "national percentile",
      "NRI inland-flood loss-rate percentile", "אחוזון שיעור נזק להצפה יבשתית (NRI)",
      "Already a national percentile", "FEMA National Risk Index (Dec 2025)"),
    I("nri_cfld_alr_pctl", Hazard.FLD, 0.15, 0, 100, Kind.MODELED, "national percentile",
      "NRI coastal-flood loss-rate percentile", "אחוזון שיעור נזק להצפה חופית (NRI)",
      "Already a national percentile; not applicable for inland counties",
      "FEMA National Risk Index (Dec 2025)"),
    I("fema_fld_dr", Hazard.FLD, 0.20, 0, 5, Kind.ADMIN, "per decade",
      "FEMA flood major-disaster declarations", "הכרזות אסון פדרליות — הצפה",
      "(judgment, unverified) 5/decade = a flood major disaster every 2 years",
      "OpenFEMA Disaster Declarations (DR) since 1990"),
    # ---- Winter ----------------------------------------------------------------
    I("snow_days_ge6in", Hazard.WIN, 0.25, 0, 4, Kind.OBSERVED, "days/yr",
      "Heavy-snow days (≥ 6 in / 15 cm)", "ימי שלג כבד (≥ 15 ס\"מ)",
      "4/yr ≈ one major snow day per winter month (Dec–Mar)",
      "NOAA NCEI GHCN-Daily 1995–2024"),
    I("snow_days_ge2in", Hazard.WIN, 0.15, 0, 15, Kind.OBSERVED, "days/yr",
      "Snow days (≥ 2 in / 5 cm)", "ימי שלג (≥ 5 ס\"מ)",
      "(judgment, unverified) 15/yr ≈ a disruptive snow day every ~8 days through Dec–Mar",
      "NOAA NCEI GHCN-Daily 1995–2024"),
    I("snow_annual_in", Hazard.WIN, 0.25, 0, 120, Kind.OBSERVED, "in/yr",
      "Mean annual snowfall", "כמות שלג שנתית ממוצעת",
      "120 in ≈ the snowiest large US metros (e.g. Syracuse, NY)",
      "NOAA NCEI GHCN-Daily 1995–2024"),
    I("nri_istm_afreq", Hazard.WIN, 0.20, 0, 2, Kind.MODELED, "events/yr",
      "NRI ice-storm frequency", "תדירות סופות קרח (NRI)",
      "2.0/yr ≈ the national 99th percentile across 3,001 counties (queried 2026-12-06)",
      "FEMA National Risk Index (Dec 2025)", cross_check=False),
    I("fema_win_dr", Hazard.WIN, 0.15, 0, 3, Kind.ADMIN, "per decade",
      "FEMA winter-storm major-disaster declarations", "הכרזות אסון פדרליות — סופות חורף",
      "3/decade = a winter major disaster every ~3 years",
      "OpenFEMA Disaster Declarations (DR) since 1990"),
    # ---- Heat ------------------------------------------------------------------
    I("days_ge100f", Hazard.HEAT, 0.60, 0, 120, Kind.OBSERVED, "days/yr",
      "Days ≥ 100°F (37.8°C)", "ימים ≥ 37.8°C",
      "120 days ≈ a third of the year; hottest US desert cities approach this",
      "NOAA NCEI GHCN-Daily 1995–2024"),
    I("days_ge95f", Hazard.HEAT, 0.40, 0, 180, Kind.OBSERVED, "days/yr",
      "Days ≥ 95°F (35°C)", "ימים ≥ 35°C",
      "180 days = half the year", "NOAA NCEI GHCN-Daily 1995–2024"),
    # ---- Cold ------------------------------------------------------------------
    I("days_le10f", Hazard.COLD, 0.60, 0, 90, Kind.OBSERVED, "nights/yr",
      "Nights ≤ 10°F (−12°C)", "לילות ≤ ‎−12°C",
      "90 nights ≈ the whole Dec–Feb winter", "NOAA NCEI GHCN-Daily 1995–2024"),
    I("days_le0f", Hazard.COLD, 0.40, 0, 45, Kind.OBSERVED, "nights/yr",
      "Nights ≤ 0°F (−18°C)", "לילות ≤ ‎−18°C",
      "45 nights = half of Dec–Feb", "NOAA NCEI GHCN-Daily 1995–2024"),
)
del I

BY_HAZARD: dict[Hazard, tuple[Indicator, ...]] = {
    h: tuple(i for i in INDICATORS if i.hazard == h) for h in Hazard
}

# Composite: weighted power mean (p=2). A severe single hazard is not averaged
# away by mild ones — one hazard is enough to close a hub.
COMPOSITE_P = 2.0
WEIGHT_PRESETS: dict[str, dict[Hazard, float]] = {
    # Wind and water cause physical damage and the longest closures; heat and
    # cold mostly cut productivity and threaten equipment and perishables.
    "default": {Hazard.HUR: 0.25, Hazard.FLD: 0.25, Hazard.WIN: 0.20, Hazard.HEAT: 0.15, Hazard.COLD: 0.15},
    "equal": {h: 0.20 for h in Hazard},
    "asset_protection": {Hazard.HUR: 0.35, Hazard.FLD: 0.35, Hazard.WIN: 0.10, Hazard.HEAT: 0.10, Hazard.COLD: 0.10},
    "continuity": {Hazard.HUR: 0.20, Hazard.FLD: 0.20, Hazard.WIN: 0.30, Hazard.HEAT: 0.15, Hazard.COLD: 0.15},
}

# Data-quality rules
MIN_COVERAGE = 0.5            # below this share of applicable weight -> "insufficient data"
HIGH_COVERAGE = 0.85
MEDIUM_COVERAGE = 0.6
MIN_CROSS_CHECK_WEIGHT = 0.25   # county-level share of a hazard needed before we test for disagreement
DISAGREEMENT_POINTS = 40      # observed vs modeled/administrative sub-score gap that lowers confidence
TIE_TOLERANCE = 2.5           # composite points within which hubs are reported as tied

BANDS = ((20, "very_low"), (40, "low"), (60, "moderate"), (80, "high"), (101, "very_high"))


def band(score: float | None) -> str | None:
    if score is None:
        return None
    return next(name for upper, name in BANDS if score < upper)


def _check() -> None:
    for h, inds in BY_HAZARD.items():
        assert abs(sum(i.weight for i in inds) - 1) < 1e-9, h
    for name, w in WEIGHT_PRESETS.items():
        assert abs(sum(w.values()) - 1) < 1e-9, name


_check()
