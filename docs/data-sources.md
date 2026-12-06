# StormIQ — Data Source Evaluation

Research note (not application code). Live API tests run 2026-12-06.
Test locations: Houston TX (Harris Co., FIPS 48201), Buffalo NY (Erie Co., 36029), Memphis TN (Shelby Co., 47157).

## Summary

| Source | Hazards | Coverage | History | Key? | Cost | Rate limit | Live test |
|---|---|---|---|---|---|---|---|
| **FEMA National Risk Index** (ArcGIS service + CSV) | Hurricane, inland flooding, coastal flooding, winter weather, heat wave, cold wave (+12 more) | Every US county & census tract | Built on decades of loss history; Dec 2025 version | No | Free | Not published; max 2,000 records/query | ✅ Harris/Erie/Shelby scores returned |
| **NCEI Access Data Service** — GHCN-Daily (`daily-summaries`) | Snowfall, snow depth, Tmax/Tmin, precipitation | ~100k US stations | 1800s–present (Memphis airport from 1948) | No | Free | Not published | ✅ Buffalo Jan 2024: 45.6 in snow |
| **NCEI Search Service** | Station lookup by bounding box | US | — | No | Free | Not published | ✅ Nearest station to a hub point (2 km) |
| **NHC HURDAT2** (text file) | Hurricane tracks, wind, pressure, landfall flags | Atlantic + E. Pacific | 1851–2025 | No | Free | Static file | ✅ 1,988 Atlantic storms; Beryl 2024 landfalls |
| **NHC CurrentStorms.json** | Active tropical cyclones | Atlantic/Pacific | Current only | No | Free | Not published | ✅ (0 active, off-season) |
| **NWS API** (api.weather.gov) | Active alerts (flood, winter, heat, hurricane), forecasts | All US | Current only | No (User-Agent required) | Free | Not published ("generous"; retry ~5 s) | ✅ 643 active alerts nationwide |
| **USGS Water Data OGC API** | River stage & discharge | ~10k+ gauges | Decades of daily values | Optional (higher limit with free key) | Free | Per-IP hourly; headers report it | ✅ Buffalo Bayou live + Harvey 2017 peak 32.1 ft |
| **NOAA NWPS** (api.water.noaa.gov) | Flood stage thresholds & status | NWS forecast gauges | Current + forecast | No | Free | Not published | ✅ Action/minor/moderate/major stages |
| **OpenFEMA Disaster Declarations** | All declared disasters by county | All US | 1953–present | No | Free | No per-IP limit; 10,000 records/call | ✅ 41 Harris Co. declarations |
| **NCEI Storm Events Database** (bulk CSV) | 48 event types incl. flood, heat, winter, tropical | All US (county *or* NWS zone) | 1950–present | No | Free | Static files | ⚠️ Works, but gaps (see below) |
| Open-Meteo archive *(non-government)* | Gridded reanalysis (ERA5) | Global | 1940–present | No | Free non-commercial only | 600/min | ✅ but underestimates snow |

## Key findings

1. **FEMA NRI is the best baseline for county hazard scoring.**
   - Since Dec 2025, the riverine flood field prefix is `IFLD` (inland flooding), not `RFLD`.
   - `*_RISKS` scores fold in exposure (population, building value), so large counties score high on almost everything. For example, Harris scores 99.9 on cold wave.
   - `*_AFREQ` (annualized frequency) and `*_ALR_NPCTL` (loss-rate percentile) separate hazards much better. Winter-weather frequency is 44.9 events/yr in Erie NY vs 1.1/yr in Harris TX.
   - FEMA requires a disclaimer that products using NRI data are not FEMA-endorsed.
2. **GHCN-Daily gives station-level ground truth for snow and temperature.** It can be joined to any hub lat/lon via the Search Service bbox query.
3. **Storm Events has real reporting gaps.**
   - About 43% of 2024 rows are keyed to NWS forecast zones, not counties. That covers most heat, winter and tropical events, so using them needs a zone→county mapping.
   - The Houston office (WFO `HGX`) has **zero rows for July 2024**, the month of Hurricane Beryl, in the current file.
   - Use this source as supplementary context only, and don't rely on damage $.
4. **Open-Meteo underestimates snowfall.** It reported 43.4 cm for Buffalo, Jan 2024; NCEI observed 45.6 in (≈116 cm). Prefer NCEI observations.
5. **OpenFEMA NFIP claims** returned 404 at `v2/FimaNfipClaims`. Not verified; not needed for the MVP.
6. **Every source is English-only.**
   - Hazard and category labels need a fixed EN/HE translation table.
   - Free-text fields (alert headlines, event narratives) need agent-side translation when the user writes in Hebrew.

## Suggested data model (for discussion)

- **Hub → county FIPS + nearest GHCN station + nearest USGS/NWPS gauge**, resolved once and cached.
- **Static layer** (refreshed rarely): NRI county hazard metrics, HURDAT2-derived hurricane passes within X km, GHCN 30-year climatology (snow days, extreme heat/cold days), OpenFEMA declaration counts.
- **Live layer** (cached a few minutes): NWS active alerts for the hub's county/zone, NWPS flood status, NHC active storms.
- Scoring is deterministic Python over these inputs. The LLM agent only calls tools that return these numbers.

## GHCN-Daily per-station daily observations (built 2026-12-06, D-46)

Used by `app/history/weather.py` for date-specific weather questions; stored in the `daily_obs` table.

- **Endpoint:** `https://www.ncei.noaa.gov/access/services/data/v1?dataset=daily-summaries&stations=<ID>&startDate=…&endDate=…&dataTypes=TMAX,TMIN,PRCP,SNOW,SNWD&format=json&units=standard&includeAttributes=true`. No key needed. One request covers about 12 years (about 16 s and 2.8 MB for a full 32-year range).
- **Stations:** each hub's `ghcn.temp_station` / `snow_station` / `prcp_station` from `data/snapshots/hubs_probe_2026-12-06.json`, 51 unique stations in total. TMAX/TMIN come from the temperature station, SNOW/SNWD from the snow station and PRCP from the precipitation station. **MIA, MSY, LAX and OAK have no snow station**, so snowfall is reported as unavailable there rather than as zero.
- **Attributes** are `mflag,qflag,sflag[,time]`:
  - mflag `T` = trace: the value is stored as 0 with `*_trace = true`, so it never meets a ≥ 0.1 in condition and is counted separately.
  - mflag `P` = missing, presumed zero: stored as missing.
  - Any non-empty qflag (failed quality check): stored as missing.
- **Latency:** recent days arrive about 6 days late (on 2026-12-06 the last data was 2026-11-30) and can be revised, which is why the worker re-fetches the last 45 days daily. Queries clamp their end date to the latest stored date and say so.
- **Loading:** run `python -m app.history.weather ingest --since 1995-01-01` once (idempotent upsert). After that, `refresh --days 45` runs daily in the worker.
- **Sanity check (Denver, USW00023062, 2025):** 26.7 in of snow, 21 days with ≥ 0.1 in, a peak of 4.0 in on 2025-02-21, and 99.7% coverage.


## NWS warning / watch / advisory history (built 2026-12-06, D-50)

- **Source:** Iowa Environmental Mesonet (IEM) archive of NWS VTEC products, `https://mesonet.agron.iastate.edu/json/vtec_events_bypoint.py?lat=&lon=&sdate=&edate=` (no key). Each product links to its IEM page.
- **Coverage:** 2005-01-01 to today. Queried by the hub's coordinates: the archive matches the point against the zone and county shapes valid when each product was issued, so renumbered zones are handled (13 of 40 hubs had their forecast zone renumbered since 2010; e.g. Charleston and Savannah in 2026, Seattle in 2025, Los Angeles in 2022–23).
- **Counting:** one product per (office, phenomenon, significance, event id, year), however often it was updated; local calendar days in effect use the hub's time zone; marine products are excluded.
- **Limitations:** counts apply to the whole zone or county that contains the hub (not the site itself); fire-weather zones are included under `fire`; very early years have fewer zone products for some offices. Informational only; no score uses it.
- **Caching:** full history per hub for 6 hours in memory; an unreachable archive returns a clear error to the agent.
