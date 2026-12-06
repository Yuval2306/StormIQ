# StormIQ — Strategic & Operational Risk Scoring (Methodology v1.0.0)

**Status: accepted 2026-12-06.**
- Code: [`backend/app/scoring/methodology.py`](../backend/app/scoring/methodology.py) (all indicators, anchors and weights) and [`engine.py`](../backend/app/scoring/engine.py) (the calculation).
- Tests: [`backend/tests/test_scoring.py`](../backend/tests/test_scoring.py).
- Full v1 output on the frozen data: [`research/data/scores_v1.txt`](../research/data/scores_v1.txt).

**The LLM never computes, adjusts or ranks scores.** Everything below runs as deterministic Python. The agent reads the results through tools.

---

## 1. What the scores mean (and don't)

| Score | Business question it answers | Horizon |
|---|---|---|
| **Strategic hazard score** (0–100, per hazard) | "How exposed is this hub's location to this hazard, based on decades of records?" | Years. Used for investment prioritization (hardening, insurance, network design) |
| **Strategic composite** (0–100) | "Overall, which hubs carry the most weather exposure?" | Years |
| **Operational level** (Normal / Elevated / High / Critical) | "Does this hub need attention in the next 72 hours?" | Hours to days |

**What a score is NOT:**
- **Not a probability.** A hurricane score of 80 does not mean an 80% chance of a hurricane.
- **Not dollars.** We have no data on the company's assets, so a score says nothing about expected loss.
- **Not site-specific.** Hub coordinates are metro logistics-cluster approximations, not actual buildings. Some inputs are county-level (see the caveats in §5).
- **Not relative to the other hubs.** Scores use fixed absolute scales (see §2), so a score of 20 means "low exposure in national terms" even if it is the highest in our network.

**Bands** apply to every 0–100 score:

| Score | Band |
|---|---|
| 0–19.9 | Very Low |
| 20–39.9 | Low |
| 40–59.9 | Moderate |
| 60–79.9 | High |
| 80–100 | Very High |

Because the scale is absolute, a composite rarely reaches "High": that would need a hub exposed to several hazards at once. Analysts should read the **per-hazard scores** for investment decisions and the composite for overall ordering.

---

## 2. Normalization — absolute anchored scales

Each indicator maps linearly from a fixed **lower anchor** (score 0) to a fixed **upper anchor** (score 100), and is clamped to that range.

**Why absolute rather than percentiles across our hubs:** a percentile score changes when a hub is added or removed, and it makes the best of a bad group look "safe". With absolute anchors, Houston's score is the same whether we track 40 hubs or 400. This is tested: `test_score_independent_of_hub_set`.

**Rules for anchors:**
1. Anchors come from **external references** where we have them, or from a physical or business meaning such as a fraction of the year or season. They are never fitted to make a ranking look right.
   - **Honest status of v1:** the NRI percentile anchors and the ice-storm anchor (a queried national p99) are externally verified.
   - The temperature and snowfall anchors are physical or seasonal fractions.
   - Several others are **judgment calls placed just above the highest value seen at our hubs**, with a plausible but **unverified** national reference. Each is marked *(judgment)* in §3:

     | Indicator | Hub max | Anchor |
     |---|---|---|
     | Heavy-rain days | 6.6 | 8 |
     | Max 1-day rain | 5.6 in | 6 in |
     | Snow days ≥ 2 in | 14.4 | 15 |
     | Hurricane passes per decade | 1.7 | 2 |
     | Tropical-storm passes per decade | 5.1 | 6 |
     | FEMA hurricane / flood DRs per decade | 4.6 | 5 |

   - **v1.1 task:** verify them by running the same station and track calculations at non-hub reference points (e.g. Mobile AL, Cape Hatteras NC, Syracuse NY, Yuma AZ, International Falls MN).
2. FEMA National Risk Index (NRI) inputs use the **national percentile across all US counties**, which is already bounded 0–100.
3. NRI frequency inputs are anchored at the **national 99th percentile across 3,001 counties**, queried from NRI on 2026-12-06.
4. Changing an anchor is a **methodology version bump** and is recorded in §9.
5. **Saturation check:** `backend/scripts/strategic_report.py` lists every hub whose raw value exceeds an upper anchor. In v1 only Buffalo (2.67/yr) and Charlotte (2.1/yr) exceed the ice-storm anchor. Both are above the national 99th percentile, so a score of 100 is correct for them.

---

## 3. Indicators, anchors and weights

Each indicator has a "kind":
- **Observed:** point measurements from the nearest qualified weather station, or hurricane track data.
- **Modeled:** FEMA's National Risk Index, at county level.
- **Administrative:** FEMA major-disaster (DR) declarations, at county level.

### Hurricane (HUR)
| Indicator | Kind | 0 → 100 anchor | Weight | Anchor rationale |
|---|---|---|---|---|
| Hurricane-force (≥ 64 kt) passes within **100 km**, per decade | observed (HURDAT2 1950–2025) | 0 → 2 | 0.40 | *(judgment)* ≈ the most exposed US mainland coasts (one passage about every 5 years) |
| Tropical-storm-force (≥ 34 kt) passes within 100 km, per decade | observed | 0 → 6 | 0.20 | *(judgment)* One about every 1.7 years, the most exposed coasts |
| FEMA hurricane / tropical-storm DR declarations, per decade | administrative (1990–) | 0 → 5 | 0.15 | *(judgment)* One every 2 years |
| NRI hurricane loss-rate national percentile | modeled | 0 → 100 | 0.25 | Already national |

Notes on the hurricane indicators:
- **Radius of 100 km (decided 2026-12-06).** Hurricane-force winds typically extend about 40–100 km from the storm centre, so a passage within 100 km plausibly brought hurricane conditions.
- **Same radius for both counts.** The tropical-storm count uses the same radius, so the two counts are consistent with each other.
- **How passes are counted.** Track points are interpolated every 10 km. A storm counts if wind ≥ 64 kt anywhere along its track within the radius, whatever its tropical or extratropical status. That is why Buffalo has one hurricane-force pass (Hazel, 1954).

**Radius sensitivity** — hurricane-force passes since 1950 for selected hubs:

| Hub | 50 km | 75 km | **100 km** | 150 km |
|---|---|---|---|---|
| MSY | 2 | 7 | **13** | 21 |
| MIA | 5 | 7 | **11** | 13 |
| CHS | 5 | 7 | **10** | 20 |
| HOU | 4 | 6 | **9** | 12 |
| TPA | 3 | 7 | **8** | 14 |
| JAX | 0 | 3 | **7** | 10 |

The ordering of Miami and Charleston flips between 100 km and 150 km, which is why the radius was an explicit decision.

### Flood (FLD)
| Indicator | Kind | Anchor | Weight | Rationale |
|---|---|---|---|---|
| Heavy-rain days (≥ 2 in / 51 mm), per year | observed (GHCN-D 1995–2024) | 0 → 8 | 0.30 | *(judgment)* ≈ the wettest Gulf Coast climates |
| Typical yearly maximum 1-day rainfall (in) | observed | 1 → 6 | 0.15 | *(judgment)* 1 in = arid West; 6 in ≈ wettest Gulf Coast |
| NRI inland-flood loss-rate national percentile | modeled | 0 → 100 | 0.20 | National |
| NRI coastal-flood loss-rate national percentile | modeled | 0 → 100 | 0.15 | National; **not applicable** inland |
| FEMA flood DR declarations, per decade | administrative | 0 → 5 | 0.20 | *(judgment)* One every 2 years |

### Winter (WIN)
| Indicator | Kind | Anchor | Weight | Rationale |
|---|---|---|---|---|
| Heavy-snow days (≥ 6 in / 15 cm), per year | observed | 0 → 4 | 0.25 | One major snow day per winter month (Dec–Mar) |
| Snow days (≥ 2 in / 5 cm), per year | observed | 0 → 15 | 0.15 | *(judgment)* A disruptive snow day about every 8 days, Dec–Mar |
| Mean annual snowfall (in) | observed | 0 → 120 | 0.25 | ≈ the snowiest large US metros (e.g. Syracuse; value not yet verified) |
| NRI ice-storm frequency (events per year) | modeled | 0 → 2.0 | 0.20 | National 99th percentile (p50 = 0.62, p99 = 1.98, max = 2.99) |
| FEMA winter-storm DR declarations, per decade | administrative | 0 → 3 | 0.15 | One about every 3 years |

### Extreme heat (HEAT) and extreme cold (COLD) — separate scores (decided 2026-12-06)
| Hazard | Indicator | Anchor | Weight | Rationale |
|---|---|---|---|---|
| HEAT | Days ≥ 100°F (37.8°C), per year | 0 → 120 | 0.60 | A third of the year; hottest US desert cities approach this |
| HEAT | Days ≥ 95°F (35°C), per year | 0 → 180 | 0.40 | Half the year |
| COLD | Nights ≤ 10°F (−12°C), per year | 0 → 90 | 0.60 | The whole Dec–Feb winter |
| COLD | Nights ≤ 0°F (−18°C), per year | 0 → 45 | 0.40 | Half of Dec–Feb |

**Within-hazard weights are expert judgment, not fitted.** Observed point data gets the larger share because it describes the hub's location rather than a whole county. Modeled and administrative inputs act as a cross-check (see §5).

### Composite
Weighted **power mean with p = 2**:

> composite = ( Σ wₕ · scoreₕ² / Σ wₕ ) ^ ½

**Why p = 2:** a hub with one severe hazard ranks above a hub with several mild ones, because one hazard is enough to close a hub. This choice was made on that principle, not by comparing rankings. For reference, p = 1 is a plain average and "max" is the single worst hazard; both remain available.

**The composite must not hide a single severe hazard:**
- The p = 2 power mean already lifts a dominant hazard, e.g. MSY 49.7 against a plain average of 30.8.
- Even so, a single "High" hazard can sit under a "Moderate" composite. Every hub result therefore carries `peak_hazard`, `peak_score` and **`peak_masked`**. The flag is true when a High or Very High hazard sits under a lower composite band.
- In v1, 11 hubs are flagged:
  - hurricane: MSY, CHS, MIA, JAX, TPA, ORF
  - flood: HOU
  - winter: BUF
  - cold: FAR
  - heat: PHX, LRD
- The dashboard shows a peak-hazard badge on these hubs, and rankings can be sorted by any single hazard.
- The agent's system prompt requires that whenever it cites a composite with `peak_masked`, it also names the peak hazard and its score, e.g. "Miami's overall score is Moderate (46.6), but its hurricane exposure is High (71.1)".
- Test: `test_peak_hazard_not_hidden_by_composite`.

**Hazard weight presets** — analysts can switch presets or set custom weights in the UI and through the agent:

| Preset | HUR | FLD | WIN | HEAT | COLD | Intent |
|---|---|---|---|---|---|---|
| **default** | 0.25 | 0.25 | 0.20 | 0.15 | 0.15 | Wind and water cause physical damage and the longest closures; temperature mostly affects productivity, equipment and perishables |
| equal | 0.20 | 0.20 | 0.20 | 0.20 | 0.20 | No prior |
| asset_protection | 0.35 | 0.35 | 0.10 | 0.10 | 0.10 | Capital-investment view |
| continuity | 0.20 | 0.20 | 0.30 | 0.15 | 0.15 | Throughput / closure-days view |

---

## 4. Missing data

| Situation | Status | Treatment |
|---|---|---|
| Value present | `ok` | Scored |
| Hazard component does not exist here (NRI null for hurricane inland, coastal flood inland, or no recorded ice storms) | `not_applicable` | **Excluded from the denominator.** Coverage is not reduced and confidence is not lowered |
| Snow station missing **and** the hub has fewer than 0.5 days/yr with max ≤ 35°F | `inferred` (= 0) | Scored as 0. Caveat `SNOW_INFERRED_FROM_TEMPERATURE`; confidence capped at medium (MIA, MSY, LAX, OAK) |
| Only a partially complete station exists (≥ 60% of Nov–Mar days, ≥ 15 valid winters) | `partial` | Scored. Caveat `PARTIAL_STATION`; confidence capped at medium (ATL, SEA, JAX, LRD snow) |
| Should exist but no usable value | `missing` | Weights are renormalized over the available inputs; caveat `MISSING_INPUT` |
| Applicable inputs present carry < 50% of the hazard's weight | — | **No score** ("insufficient data"). We never show a number built from too little evidence |

**Missing data can never make a hub look safer than the evidence allows:**
1. Missing is never zero. Zero is used only for an explicit structural zero (`inferred`), which requires positive evidence and carries a caveat.
2. The score renormalizes over the available inputs. In addition, the **range widens to cover the missing input at 0 *and* at 100**, so the true value always stays inside the reported range.
3. Confidence drops with coverage, and fewer than 50% of the weight means no score at all.
4. At hub level, an unscored hazard sets `composite_complete = false`, and the composite range treats that hazard as anywhere from 0 to 100.
5. The UI marks incomplete hubs, and the agent must mention it.

Tests: `test_missing_input_widens_range_to_full_plausible_span`, `test_unscored_hazard_widens_composite_range`.

**Station rules.** We search NCEI for stations within about 50 km that cover 1995–2024, preferring first-order airport (USW) stations within 40 km.
- **A station qualifies** when it has ≥ 85% of days with data. For snow, this is judged over Nov–Mar only.
- **A year counts** when it has ≥ 90% of its days.
- **An average needs** at least 20 valid years (15 for partial snow stations).

**Applied to our 40 hubs:** every hub has a score on every hazard. No input is missing in the v1 snapshot.

---

## 5. Uncertainty and confidence

Every hazard score carries:
- **range**: the leave-one-indicator-out minimum and maximum, i.e. how far the score moves if any single source is wrong. The composite range is the composite of the hazard ranges.
- **confidence** (high / medium / low), built in four steps:
  1. **Start from coverage:** high if ≥ 0.85, medium if ≥ 0.60, otherwise low.
  2. **Cap at medium** if any input is `partial` or `inferred`.
  3. **Cross-check observed vs county-level data:** if observed inputs and modeled/administrative inputs differ by more than **40 points**, confidence drops one level and the score gets caveat `SOURCE_DISAGREEMENT`.
     - The test runs only when the county-level inputs carry at least 25% of the weight.
     - It runs only when they measure the same phenomenon. Ice storms are not compared with snowfall.
  4. **Caveat `COUNTY_LEVEL_INPUT`:** added when the score is ≥ 20 and more than half of it comes from county-level inputs.
- **Rank stability:** composite ranks are recomputed 2,000 times with hazard weights perturbed (Dirichlet, concentration 20, fixed seed, so the result is deterministic). The 5th–95th percentile rank is reported, e.g. MSY is rank 1, ranging 1–5, while PHX is rank 9, ranging 1–28, because its exposure is a single hazard and depends heavily on the heat weight.
- **Ties:** hubs whose composites differ by less than **2.5 points** are reported as `tied_with` each other. The agent must say so rather than claim a strict order (eval C4).

**Where v1 confidence is medium, and why:**

| Hub · hazard | Reason |
|---|---|
| FLD: PHX, LAX, OAK, SEA | FEMA and NRI flood activity (county-wide, e.g. Maricopa or LA County) far exceeds the hub's observed heavy rain |
| FLD: FAR, STL | Riverine and snowmelt flooding (FEMA) is not captured by rainfall (see §8) |
| FLD: MSY | Rain is extreme, but New Orleans' flood disasters are declared as hurricanes |
| FLD: BUF | Disagreement between observed rainfall and county-level flood inputs |
| HUR: LRD | NRI rates Webb County's hurricane loss rate high, but few tracks passed within 100 km |
| WIN | Snow is inferred or comes from a partial station |

---

## 6. v1 results (frozen snapshot 2026-12-06)

**Top 5 and bottom 5 per hazard:**

| Hazard | Top 5 | Bottom 5 |
|---|---|---|
| HUR | MSY 84.6, CHS 74.2, MIA 71.1, JAX 67.0, TPA 62.7 | OMA, PDX, RNO, SEA, SLC (0) |
| FLD | HOU 65.7, MIA 60.1, SDF 54.1, MEM 54.0, BNA 52.4 | LRD, RNO, DEN, PDX, SLC |
| WIN | BUF 79.2, BOS 48.1, DTW 41.4, FAR 34.7, MSP 32.3 | TPA, LRD, OAK, JAX, PHX |
| HEAT | PHX 89.0, LRD 65.8, DFW 27.7, SAT 26.5, OKC 14.9 | FAR, DTW, OAK, SEA, BUF |
| COLD | FAR 83.7, MSP 48.2, OMA 24.9, CHI 19.0, DEN 17.0 | PDX, PHX, SAT, SAV, TPA |

**Composite (default weights)**, with the rank range under weight perturbation in brackets:
- **Top:** MSY 49.7 [1–5], MIA 46.6 [2–5], HOU 45.5 [1–6], CHS 42.7 [3–8], FAR 40.4 [1–15], JAX 40.3, BUF 39.7, TPA 39.1, PHX 37.4 [1–28]
- **Bottom:** RNO 10.8, PDX 11.3, SLC 13.2, CVG 15.0, DEN 15.2, ATL 17.3

**Golden scores**, verified by hand arithmetic in `tests/test_scoring.py`:
- **BUF winter = 79.2**, computed as:
  - 0.25 × 82.5 (3.3 heavy-snow days / 4)
  - \+ 0.15 × 96.0 (14.4 snow days / 15)
  - \+ 0.25 × 80.4 (96.5 in / 120)
  - \+ 0.20 × 100 (2.67 ice storms/yr, above the national p99)
  - \+ 0.15 × 27.1 (3 FEMA DRs in 36.9 yr = 0.81/decade, / 3)
- **MIA hurricane = 71.1**, computed as:
  - 0.40 × 72.4 (11 hurricane passes / 76 yr = 1.45/decade, / 2)
  - \+ 0.20 × 59.2 (27 tropical-storm passes = 3.55/decade, / 6)
  - \+ 0.15 × 59.6 (11 FEMA DRs = 2.98/decade, / 5)
  - \+ 0.25 × 85.3 (NRI percentile)
- **PHX heat = 89.0**, computed as:
  - 0.60 × 94.1 (112.9 days ≥ 100°F / 120)
  - \+ 0.40 × 81.3 (146.3 days ≥ 95°F / 180)

---

## 7. Operational score (current conditions)

The operational score is computed every 10 minutes from NWS active alerts (`status=actual`). NHC and NWPS products are planned, not in v1 (they mostly duplicate NWS hurricane and flood warnings for our hubs).

**1. Points per active alert affecting the hub.** An alert affects the hub when its zone list contains the hub's NWS forecast zone or county (UGC match). Each hub–alert link records `matched_on` (`zone` or `county`), because a county-wide match (e.g., a river Flood Warning somewhere in Maricopa County) is weaker evidence than a forecast-zone match.

| NWS event (examples) | Base points |
|---|---|
| Hurricane Warning, Storm Surge Warning, Extreme Wind Warning, Blizzard Warning, Ice Storm Warning, Flash Flood Emergency | 90 |
| Hurricane Watch, Tropical Storm Warning, Flash Flood Warning, Flood Warning (major/moderate), Winter Storm Warning, Excessive/Extreme Heat Warning, Extreme Cold Warning | 70 |
| Tropical Storm Watch, Winter Storm Watch, Flood Watch, Heat Advisory, Wind Chill/Cold Advisory, Winter Weather Advisory, Flood Advisory | 40 |
| Other weather statements | 10 |

**2. Multipliers:**
- **Timing:** onset already started or within 24 h → ×1.0; 24–48 h → ×0.8; 48–72 h → ×0.6.
- **Timing beyond 72 h, or after the alert has ended:** ×0 (the alert is ignored).
- **Certainty:** Observed or Likely → ×1.0; Possible → ×0.8; Unknown or unspecified → ×0.9.

**3. Hub level:**
- Each **event type counts once**, at its highest-scoring alert (five overlapping Flood Warnings are one flood signal, not five).
- Raw score = the highest event-type score + 10% of the sum of the other event types' scores, capped at 100.
- Levels: **Normal** < 25 ≤ **Elevated** < 50 ≤ **High** < 75 ≤ **Critical**.

**4. Alerts on level changes (scheduled, decided 2026-12-06):**
- The scheduler compares each hub's level with its previous level and sends an in-app alert plus email when the hub **crosses a level**.
- **Hysteresis:** a hub goes *up* a level as soon as it crosses a threshold. It goes *down* only after staying more than 5 points below the threshold for 2 consecutive runs. This avoids alert flapping.
- Strategic scores are recomputed daily. A strategic **band** change also triggers a (rare) alert.
- Alerts carry the triggering NWS alert IDs, so every notification is traceable to its source.

---

## Storm history and shared-storm exposure

**Informational only. Nothing here feeds any score.** The storm list is the individual HURDAT2 storms behind the two hurricane counts in §3. It drives the drill-down ("the 8 hurricane-force storms behind Tampa's count") and the map's track layer. Shared-storm exposure asks how often two hubs were hit by the same storm, for example whether Savannah is a safe backup for Jacksonville.

- **Data:** `backend/data/snapshots/storms_100km_2026-12-06.json`, built by `backend/scripts/build_storm_history.py`. The script uses the same HURDAT2 files, parsing, 10 km track interpolation, distance and wind thresholds as the snapshot probe. It refuses to write the file unless all 40 hubs reproduce the snapshot counts exactly. A test checks this as well.
- **Storm within 100 km:** any interpolated track point (points about 10 km apart) came within 100 km of the hub since 1950. *Closest distance* is measured to those interpolated points.
- **Hurricane-force / TS-force at a hub:** some point within 100 km had wind ≥ 64 kt / ≥ 34 kt, whatever the storm's tropical or extratropical status. These flags are exactly what the §3 counts count. Every hurricane-force storm is also TS-force. Storms that came within 100 km only below 34 kt are listed but count toward neither number.
- **Intensity near the hub:** the highest interpolated wind within 100 km, floored to whole knots. **Category** is the Saffir-Simpson label for that wind (TD < 34 kt, TS 34–63, CAT1 64–82, CAT2 83–95, CAT3 96–112, CAT4 113–136, CAT5 ≥ 137). It is a wind label only, applied whatever the storm's status at that point. A few weak systems (9 hub rows, all below 34 kt) have stretches with no HURDAT2 wind estimate. Those stretches are left out of the displayed wind and marked `wind_missing`; none of them affects a count.
- **Tracks:** 6-hourly best-track points (00, 06, 12, 18 UTC), lat/lon rounded to 2 decimals, with wind in kt.
- **Shared hurricane-force storms (hubs A, B):** storms that were hurricane-force within 100 km of both A and B. **Shared TS-force storms** are the same with ≥ 34 kt, so they include the shared hurricane-force storms. A shared storm need not have hit both hubs at the same time or with the same intensity.
- **Share** = shared hurricane-force storms ÷ the smaller of A's and B's hurricane-force counts. It is null when that count is 0. The share is symmetric. A share of 1.0 means every hurricane-force storm at the less-exposed hub also hit the other hub. `share_ts_force` is the same calculation with TS-force storms. Example: JAX has 7 hurricane-force storms and SAV has 5. They share 2, David (1979) and Matthew (2016), so the share is 2 ÷ 5 = 0.4. They share 19 TS-force storms, so `share_ts_force` is 19 ÷ 31 = 0.61.
- **Caveat:** small counts make the share coarse (one storm can move it by 0.2 or more). It describes the past 76 seasons, not a probability.

---

## 8. Known limitations (v1)

| # | Limitation | Effect | Mitigation / plan |
|---|---|---|---|
| L1 | **Riverine and snowmelt flooding** are only indirectly captured, through FEMA DRs and the NRI loss rate. Rainfall indicators miss river floods driven by upstream snowmelt (FAR's Red River) or by regional rain (STL's Mississippi). | FAR and STL flood scores are likely understated; both are flagged `SOURCE_DISAGREEMENT`. | v1.1: add an indicator for how often USGS/NWPS gauges exceed flood stage. |
| L2 | **Storm-surge flooding is counted under hurricane, not flood.** New Orleans' flood disasters are declared as hurricanes, so MSY has 0 FEMA flood DRs. | MSY flood medium-confidence; no double counting. | The agent explains the reason (caveat on MSY flood). |
| L3 | **Heat uses air temperature, not heat index.** Humidity is ignored. | Humid hubs (MIA, HOU, MSY) score low on heat despite oppressive conditions. | v1.1: add a heat-index indicator from hourly data. |
| L4 | **County-level inputs** (NRI, FEMA) describe the whole county. Maricopa, LA, King and Cook counties are large and varied. | Flood scores for PHX, LAX, OAK and SEA lean high; flagged. | Observed point data carries the majority weight; caveats shown. |
| L5 | **FEMA declarations measure disasters *and* politics/funding.** Counts depend on state requests and thresholds, and statewide declarations inflate large states. | Administrative inputs carry only 15–20% of weight. | Documented. |
| L6 | **"Freezing" FEMA declarations count under winter.** These include Florida citrus freezes. | MIA, TPA and JAX winter scores are slightly above 0. | v1.1: move them to COLD. |
| L7 | **Hub coordinates are metro approximations, not facilities.** | Point indicators describe the metro's airport station, not a specific building. | Replace with real facility coordinates when the company provides them. |
| L8 | **Climate trend is not modeled.** Scores reflect 1995–2024 observations, hurricane tracks since 1950 and FEMA records since 1990. | Warming trends (more heat, less snow) are not projected. | `get_hazard_history` shows yearly series so analysts can see trends. |
| L9 | **NRI heat-wave, cold-wave and winter-weather frequencies are excluded.** NRI defines these relative to local climate (e.g. PHX heat-wave frequency 19.8/yr vs MEM 21.7/yr), and the counts grow with county area. | Not a gap: the observed thresholds measure the same things absolutely. | Shown as context only. |
| L10 | **Contiguous US only.** All 40 hubs are in the contiguous US. | Alaska, Hawaii and territories would need different data sources (no HURDAT/NRI parity). | Out of scope. |
| L12 | **Several upper anchors are unverified judgment calls** placed just above our hubs' maxima (§2) | If a much more extreme US location exists, hubs near the top of those indicators are slightly overstated | v1.1: verify at non-hub reference points; any change is a version bump |
| L11 | **Within-hazard and hazard weights are expert judgment** and have not been validated against outage data. | Rankings in the middle of the pack are sensitive to weights. | Presets, custom weights, rank-stability intervals and tie reporting. |

---

## 9. Revision log — changes made after seeing results

**Guardrail:** a methodology change is only allowed with a **mechanism** (a measurable bias or a definitional error), never "the ranking looked wrong". Before the first run we pre-registered the hubs we expected at the top and bottom of each hazard. Where v1 still disagrees with those expectations, we kept the data's answer.

| Version | Change | Mechanism (why) | Evidence |
|---|---|---|---|
| v0 → v1 | Dropped NRI **inland-flood frequency**; added observed heavy-rain days and max 1-day rain | NRI frequency counts events per county per year, so it grows with county area. Maricopa (PHX) scored 100. | PHX was #1 for flood in v0; observed heavy-rain days are 0.1/yr at PHX vs 6.6/yr at MIA |
| v0 → v1 | Hurricane pass radius 150 km → **100 km**; tropical-storm radius made consistent | 150 km exceeds the typical hurricane-force wind radius, and v0 used two inconsistent radii. | Sensitivity table in §3; user decision |
| v0 → v1 | FEMA categories: incident type + title keywords (SNOW, ICE STORM, BLIZZARD, HURRICANE, TROPICAL STORM); removed the "WINTER" title match and the "Coastal Storm" incident type from hurricane | California "severe winter storms" are rainstorms; "Coastal Storm" is mostly nor'easters | LAX winter DRs 12 → 3 |
| v0 → v1 | NRI nulls treated as **not applicable** rather than missing | NRI leaves a hazard null where it doesn't model it, so null means the hazard is absent. Treating it as missing wrongly lowered confidence for inland hubs. | Fixes the "medium" hurricane confidence at FAR, MSP, DEN, etc. |
| v0 → v1 | Upper anchors re-derived (snow 80 → 120 in, ≥100°F days 60 → 120, ≤10°F nights 40 → 90, ice storms 1.5 → 2.0 = national p99); several remain judgment calls (§2, L12) | The v0 anchors were set near our sample's maximum, which clamped FAR, MSP, PHX, LRD and BUF at 100 and contradicted the absolute-scale rule | Saturation check (§2) now flags only BUF and CLT ice storms, which are above the national p99 |
| v0 → v1 | **Dropped NRI heat-wave, cold-wave and winter-weather** from scoring | Locally relative definitions plus county-size bias (L9). Their national loss-rate percentiles were also incoherent (MIA cold-wave loss rate at the 91st percentile, MSP at the 6th). | Data inspection 2026-12-06 |
| v0 → v1 | **Extreme temperature split into HEAT and COLD** | User decision. A single max(heat, cold) hid the second hazard. | — |
| v0 → v1 | Confidence: the disagreement test runs only between indicators of the same phenomenon and only when county-level inputs carry ≥ 25% of the weight; the `COUNTY_LEVEL_INPUT` caveat applies only when county inputs make up most of a material (≥ 20) score | v0 compared ice storms with snowfall and flagged a county caveat on nearly every score, so neither signal carried information | Affects confidence and caveats only; no score changed |
| v1 (operational, build) | Operational score: **one contribution per NWS event type**; certainty Unknown ×0.9; `matched_on` recorded | Several NWS offices issue one Flood Warning per river gauge, so a single flood situation produced five stacked alerts. That is a counting artefact, not five hazards. | First live poll 2026-12-06: PHX scored 98 (Critical) from five county-wide Maricopa river Flood Warnings (dam releases); after the fix PHX is High |

**Pre-registered expectations vs v1 (kept as the data says):**
- **Hurricane:** we expected HOU in the top 5. It is 6th (61.6), just behind TPA (62.7) and JAX (67.0). HOU actually has *more* hurricane-force passes (9 vs 8 and 7). It ranks lower because of fewer FEMA hurricane declarations (2.4 per decade vs 3.5 at TPA and 4.6 at JAX), which is partly an administrative artefact (L5), and fewer tropical-storm passes than JAX. HOU and TPA are tied (within 2.5 points).
- **Flood:** we expected FAR and STL in the top 5. STL is 6th, but FAR is 24th. That is limitation L1; it is flagged (medium confidence, `SOURCE_DISAGREEMENT`) rather than fixed by tuning.
- **Winter:** DEN and SLC rank below BOS and DTW because the eastern hubs combine snow with ice storms and FEMA winter disasters.
- **Cold:** the new anchors (≤10°F nights 0→90, ≤0°F nights 0→45) put MSP's cold score at 48.2, against 97.7 in the clamped v0. With HEAT and COLD now separate, MSP's composite rank is 19th. It was 5th–6th in v0.
- **No composite above "Moderate":** no hub is exposed to several hazards at once on the absolute scale (MSY is the top composite at 49.7).
- **Composite:** OAK and LAX are mid-pack (28th and 24th), not bottom, because of county-level flood inputs (L4, flagged).
