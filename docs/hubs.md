# StormIQ — The 40 Distribution Hubs

**Data:** [`backend/data/hubs.csv`](../backend/data/hubs.csv). It holds, for each hub: ID, English and Hebrew name, state, region, coordinates, port flag, county FIPS and notes.

**Per-hub data quality:** [`backend/data/snapshots/hubs_probe_2026-12-06.json`](../backend/data/snapshots/hubs_probe_2026-12-06.json). It holds, for each hub:
- the station IDs used, their distance and completeness
- the NWS forecast zone and county
- the hurricane IDs counted

## Selection criteria
- **The four required cities:** Miami, Houston, Denver, Dallas.
- **Logistics relevance.** Every hub is at least one of:
  - a major seaport (16 hubs)
  - a national air-cargo hub (MEM, SDF, CVG, IND, ATL, MIA)
  - a rail or intermodal hub (CHI, MKC, STL, OMA, CMH)
  - an interstate crossroads
  - a border crossing (LRD, BUF, DTW)
- **Geographic spread:**

  | Region | Hubs | Count |
  |---|---|---|
  | Southeast | MIA, TPA, JAX, SAV, CHS, ATL, CLT, BNA, MEM | 9 |
  | Northeast | ORF, EWR, BOS, PHL, BAL, BUF | 6 |
  | Midwest | SDF, CVG, IND, CMH, DTW, CHI, MSP, FAR, MKC, STL, OMA | 11 |
  | South Central | OKC, DFW, HOU, SAT, LRD, MSY | 6 |
  | Mountain West | DEN, SLC, PHX, RNO | 4 |
  | West Coast | LAX, OAK, SEA, PDX | 4 |

- **Each hazard has a hub at its extreme:**
  - hurricane: MSY, MIA, CHS
  - flood: HOU, MEM, SDF
  - snow: BUF (lake effect)
  - ice: CLT, OKC, DFW
  - heat: PHX, LRD
  - cold: FAR, MSP
- **Mild "control" hubs:** OAK, LAX, SEA, PDX. They test that the system does not invent risk.

## Assumptions
1. **Coordinates are metro logistics-cluster approximations,** near the port, airport cargo area or main intermodal yard. They are not the company's actual facilities, which we don't have. Replacing them later only requires editing `hubs.csv` and re-running ingestion.
2. **Contiguous US only** (limitation L10).
3. **Baltimore was moved** from 39.26,−76.57 (inside the harbor, where NWS returned no land zone) to 39.29,−76.61.
4. **IDs use the familiar airport or city code,** e.g. CHI rather than ORD because the hub is the rail cluster, and MKC for Kansas City's downtown rail yards.
5. **Hebrew names are standard transliterations.** Please review them; they are in the `name_he` column.

## Data coverage per hub (frozen snapshot 2026-12-06)
- **Temperature and rain:** every hub has a qualifying station (≥ 85% complete, ≥ 20 valid years, 1995–2024). All but LRD use first-order airport (USW) stations.
- **Snow:**
  - 32 hubs have a full-quality station.
  - 4 hubs use a partial station with lower confidence: ATL (22 winters), SEA (17), JAX (16) and LRD (24).
  - 4 hubs have snow inferred as zero from the temperature record: MIA, MSY, LAX and OAK.
- **NRI and FEMA:** all 40 counties matched.
