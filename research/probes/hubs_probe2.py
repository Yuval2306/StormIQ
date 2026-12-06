"""Validate 40 candidate hubs against real data sources and compute preliminary
strategic-risk inputs. Research prototype only (not app code)."""
import json, math, sys, time, re, urllib.request, urllib.parse, io, gzip
from concurrent.futures import ThreadPoolExecutor

OUT = sys.argv[1]
UA = {"User-Agent": "StormIQ-research/0.1"}

HUBS = [  # id, name, state, lat, lon, archetype
 ("MIA","Miami","FL",25.79,-80.29,"Port + air cargo; tropical, hurricane-exposed"),
 ("TPA","Tampa","FL",27.96,-82.45,"Port; Gulf hurricane + surge"),
 ("JAX","Jacksonville","FL",30.40,-81.55,"Port (JAXPORT); Atlantic hurricane"),
 ("SAV","Savannah","GA",32.12,-81.15,"Major container port; hurricane"),
 ("CHS","Charleston","SC",32.90,-79.97,"Container port; hurricane + coastal flood"),
 ("ORF","Norfolk","VA",36.88,-76.30,"Port of Virginia; hurricanes + nor'easters + tidal flooding"),
 ("EWR","Newark","NJ",40.69,-74.15,"Port of NY/NJ + EWR; nor'easters, coastal flood"),
 ("BOS","Boston","MA",42.36,-71.06,"Port + metro DC; blizzards"),
 ("PHL","Philadelphia","PA",39.90,-75.20,"Port + I-95 corridor"),
 ("BAL","Baltimore","MD",39.29,-76.61,"Port; mid-Atlantic mixed"),
 ("BUF","Buffalo","NY",42.89,-78.85,"Canada border crossing; lake-effect snow extreme"),
 ("ATL","Atlanta","GA",33.64,-84.43,"Air cargo + SE distribution; ice storms, heat"),
 ("CLT","Charlotte","NC",35.21,-80.94,"SE distribution; ice, tropical remnants"),
 ("BNA","Nashville","TN",36.13,-86.68,"Central distribution; flash flooding, tornadoes"),
 ("MEM","Memphis","TN",35.04,-89.98,"Global air cargo hub + Mississippi River; flood, ice"),
 ("SDF","Louisville","KY",38.17,-85.74,"Global air cargo hub; Ohio River flooding"),
 ("CVG","Cincinnati / N. Kentucky","KY",39.05,-84.66,"Air cargo hub; Ohio River"),
 ("IND","Indianapolis","IN",39.72,-86.29,"Air cargo + I-65/I-70 crossroads"),
 ("CMH","Columbus","OH",39.81,-82.93,"Rickenbacker intermodal + air cargo"),
 ("DTW","Detroit","MI",42.33,-83.05,"Canada border (auto supply chain); snow"),
 ("CHI","Chicago","IL",41.83,-87.73,"Largest US rail intermodal hub; snow, cold"),
 ("MSP","Minneapolis","MN",44.95,-93.20,"Upper Midwest distribution; extreme cold, snow"),
 ("FAR","Fargo","ND",46.88,-96.79,"Northern Plains; extreme cold, Red River flooding"),
 ("MKC","Kansas City","MO",39.10,-94.58,"Rail + I-35/I-70 hub; heat, flooding"),
 ("STL","St. Louis","MO",38.63,-90.20,"Rail + river port; Mississippi flooding"),
 ("OMA","Omaha","NE",41.26,-95.94,"Rail (UP HQ); Missouri River flooding, cold"),
 ("OKC","Oklahoma City","OK",35.47,-97.52,"I-35/I-40 crossroads; ice storms, heat"),
 ("DFW","Dallas","TX",32.78,-96.80,"Major inland DC + air cargo; heat, ice storms"),
 ("HOU","Houston","TX",29.73,-95.27,"Port of Houston; hurricane, flooding, heat"),
 ("SAT","San Antonio","TX",29.42,-98.49,"I-35 corridor; heat, flash flooding"),
 ("LRD","Laredo","TX",27.53,-99.49,"Busiest US-Mexico land port; extreme heat"),
 ("MSY","New Orleans","LA",29.95,-90.07,"Mississippi River port; hurricane + surge"),
 ("DEN","Denver","CO",39.75,-104.99,"Mountain West hub; upslope snowstorms"),
 ("SLC","Salt Lake City","UT",40.76,-111.95,"Intermountain distribution; snow, heat"),
 ("PHX","Phoenix","AZ",33.43,-112.01,"SW distribution; extreme heat"),
 ("RNO","Reno","NV",39.53,-119.81,"West Coast overflow DCs; high desert, snow"),
 ("LAX","Los Angeles / Long Beach","CA",33.77,-118.22,"Largest US port complex; mild (control) + heat"),
 ("OAK","Oakland","CA",37.80,-122.30,"Port; mild maritime (control)"),
 ("SEA","Seattle / Tacoma","WA",47.58,-122.33,"Northwest Seaport Alliance; mild, atmospheric rivers"),
 ("PDX","Portland","OR",45.58,-122.70,"Columbia River port; ice storms, mild"),
]

STFIPS = {"AL":"01","AZ":"04","CA":"06","CO":"08","FL":"12","GA":"13","IL":"17","IN":"18","KY":"21","LA":"22","MA":"25","MD":"24","MI":"26","MN":"27","MO":"29","NE":"31","NV":"32","NJ":"34","NY":"36","NC":"37","ND":"38","OH":"39","OK":"40","OR":"41","PA":"42","SC":"45","TN":"47","TX":"48","UT":"49","VA":"51","WA":"53"}

def get(url, accept="application/json", raw=False, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={**UA, "Accept": accept})
            with urllib.request.urlopen(req, timeout=120) as r:
                b = r.read()
                return b if raw else json.loads(b)
        except Exception as e:
            if i == tries - 1:
                raise
            time.sleep(2 * (i + 1))

def km(a, b, c, d):
    p = math.pi / 180
    h = math.sin((c - a) * p / 2) ** 2 + math.cos(a * p) * math.cos(c * p) * math.sin((d - b) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))

def nws(h):
    p = get(f"https://api.weather.gov/points/{h[3]},{h[4]}", "application/geo+json")["properties"]
    county = p["county"].rsplit("/", 1)[1]; zone = p["forecastZone"].rsplit("/", 1)[1]
    st = county[:2]; fips = STFIPS[st] + county[3:]
    return {"county_ugc": county, "zone_ugc": zone, "cwa": p["gridId"], "fips": fips}

def candidates(lat, lon, dtype):
    q = urllib.parse.urlencode({"dataset": "daily-summaries", "bbox": f"{lat+0.45},{lon-0.55},{lat-0.45},{lon+0.55}",
                                "startDate": "1995-01-01", "endDate": "2024-12-31", "dataTypes": dtype, "limit": "100"})
    d = get("https://www.ncei.noaa.gov/access/services/search/v1/data?" + q)
    res = []
    for r in d.get("results", []):
        loc = (r.get("location") or {}).get("coordinates"); st = (r.get("stations") or [{}])[0]
        if not loc or not st.get("id"): continue
        if (r.get("startDate") or "9")[:4] > "1995" or (r.get("endDate") or "0")[:4] < "2024": continue
        res.append((km(lat, lon, loc[1], loc[0]), st["id"], st.get("name")))
    res.sort()
    # prefer first-order (USW) stations if within 40 km
    usw = [x for x in res if x[1].startswith("USW") and x[0] <= 40]
    return (usw + [x for x in res if x not in usw])[:4]

import os, pathlib
CACHE = pathlib.Path(os.path.dirname(os.path.abspath(__file__))) / "ghcn_cache"
CACHE.mkdir(exist_ok=True)
def station_series(sid, dtypes):
    f = CACHE / f"{sid}_{dtypes.replace(',', '-')}.json"
    if f.exists():
        return json.load(open(f))
    q = urllib.parse.urlencode({"dataset": "daily-summaries", "stations": sid, "startDate": "1995-01-01",
                                "endDate": "2024-12-31", "dataTypes": dtypes, "units": "standard", "format": "json"})
    d = get("https://www.ncei.noaa.gov/access/services/data/v1?" + q)
    json.dump(d, open(f, "w"))
    return d

TOTAL_DAYS = 10958
COLD = {"11","12","01","02","03"}
COLD_DAYS = 4537  # Nov-Mar days in 1995-2024 (approx)
MIN_VALID_YEARS = 20
def pick_station(lat, lon, var):
    tried = []
    for dist, sid, name in candidates(lat, lon, var):
        rows = station_series(sid, var)
        if var == "SNOW":  # snow is judged on the cold season only (Nov-Mar)
            n = sum(1 for r in rows if r.get(var) not in (None, "") and r["DATE"][5:7] in COLD)
            comp = n / COLD_DAYS
        else:
            n = sum(1 for r in rows if r.get(var) not in (None, ""))
            comp = n / TOTAL_DAYS
        tried.append({"id": sid, "name": name, "km": round(dist, 1), "completeness": round(comp, 3)})
        if comp >= 0.85:
            return sid, name, round(dist, 1), comp, rows, tried
    return None, None, None, 0, [], tried

MIN_VALID_SNOW_PARTIAL = 15
def snow_seasons(rows):
    seasons = {}  # winter season keyed by the year it ends (Jul-Jun)
    for r in rows:
        if r.get("SNOW") in (None, ""): continue
        y = int(r["DATE"][:4]) + (1 if int(r["DATE"][5:7]) >= 7 else 0)
        sv = float(r["SNOW"]); a = seasons.setdefault(y, [0, 0, 0.0, 0])
        a[0] += sv >= 2; a[1] += sv >= 6; a[2] += sv; a[3] += r["DATE"][5:7] in COLD
    return [v for y, v in seasons.items() if 1996 <= y <= 2024 and v[3] >= 136]  # >=90% of Nov-Mar days

def ghcn(h):
    out = {}
    sid, name, dist, comp, rows, tried = pick_station(h[3], h[4], "TMAX")
    out["temp_station"] = {"id": sid, "name": name, "km": dist, "completeness": round(comp, 3), "tried": tried}
    if sid:
        rows = station_series(sid, "TMAX,TMIN")
        yrs = {}
        for r in rows:
            y = r["DATE"][:4]; a = yrs.setdefault(y, [0, 0, 0, 0, 0, 0, 0])
            if r.get("TMAX") not in (None, ""):
                t = float(r["TMAX"]); a[0] += t >= 100; a[1] += t >= 95; a[4] += 1; a[6] += t <= 35
            if r.get("TMIN") not in (None, ""):
                t = float(r["TMIN"]); a[2] += t <= 10; a[3] += t <= 0; a[5] += 1
        hot = [v for v in yrs.values() if v[4] >= 329]   # >=90% of days with TMAX
        cold = [v for v in yrs.values() if v[5] >= 329]
        out["temp_valid_years"] = [len(hot), len(cold)]
        if len(hot) >= MIN_VALID_YEARS:
            out["days_ge100"] = round(sum(v[0] for v in hot) / len(hot), 1)
            out["days_ge95"] = round(sum(v[1] for v in hot) / len(hot), 1)
            out["days_tmax_le35"] = round(sum(v[6] for v in hot) / len(hot), 2)
        if len(cold) >= MIN_VALID_YEARS:
            out["days_le10"] = round(sum(v[2] for v in cold) / len(cold), 1)
            out["days_le0"] = round(sum(v[3] for v in cold) / len(cold), 1)
    sid, name, dist, comp, rows, tried = pick_station(h[3], h[4], "SNOW")
    quality = "full"
    if not sid:  # fallback: best partially-complete station (>=0.6 Nov-Mar completeness) by valid seasons
        best = None
        for t in tried:
            if t["completeness"] < 0.6: continue
            r2 = station_series(t["id"], "SNOW"); n = len(snow_seasons(r2))
            if n >= MIN_VALID_SNOW_PARTIAL and (best is None or n > best[0]): best = (n, t, r2)
        if best:
            n, t, rows = best; sid, name, dist, comp, quality = t["id"], t["name"], t["km"], t["completeness"], "partial"
    out["snow_station"] = {"id": sid, "name": name, "km": dist, "completeness": round(comp, 3), "quality": quality, "tried": tried}
    if sid:
        valid = snow_seasons(rows)
        out["snow_valid_seasons"] = len(valid)
        if len(valid) >= (MIN_VALID_YEARS if quality == "full" else MIN_VALID_SNOW_PARTIAL):
            out["snow_quality"] = quality
            out["snow_days_ge2"] = round(sum(v[0] for v in valid) / len(valid), 1)
            out["snow_days_ge6"] = round(sum(v[1] for v in valid) / len(valid), 1)
            out["snow_annual_in"] = round(sum(v[2] for v in valid) / len(valid), 1)
    return out

NRI_FIELDS = ["STCOFIPS", "COUNTY", "STATE", "NRI_VER"] + [f"{p}_{s}" for p in ("HRCN", "IFLD", "CFLD", "WNTW", "HWAV", "CWAV", "ISTM") for s in ("AFREQ", "ALR_NPCTL", "EALR", "EALS", "RISKS")]
def nri(fips_list):
    b = "https://services.arcgis.com/XG15cJAlne2vxtgt/arcgis/rest/services/National_Risk_Index_Counties/FeatureServer/0"
    fl = {x["name"] for x in get(b + "?f=json")["fields"]}
    f = [x for x in NRI_FIELDS if x in fl]
    where = "STCOFIPS IN (" + ",".join(f"'{x}'" for x in fips_list) + ")"
    d = get(b + "/query?" + urllib.parse.urlencode({"where": where, "outFields": ",".join(f), "returnGeometry": "false", "f": "json"}))
    return {a["attributes"]["STCOFIPS"]: a["attributes"] for a in d["features"]}, sorted(set(NRI_FIELDS) - fl)

def hurdat():
    tracks = []
    for idx, pat in (("https://www.nhc.noaa.gov/data/hurdat/", r'href="(hurdat2-1851[^"]+\.txt)"'),
                     ("https://www.nhc.noaa.gov/data/hurdat/", r'href="(hurdat2-nepac[^"]+\.txt)"')):
        names = sorted(set(re.findall(pat, get(idx, "text/html", raw=True).decode())))
        txt = get(idx + names[-1], "text/plain", raw=True).decode()
        sid = None
        for line in txt.splitlines():
            parts = [p.strip() for p in line.split(",")]
            if re.match(r"^(AL|EP|CP)\d{6}$", parts[0]):
                sid = parts[0]; continue
            yr = int(parts[0][:4])
            if yr < 1950: continue
            la = float(parts[4][:-1]) * (1 if parts[4][-1] == "N" else -1)
            lo = float(parts[5][:-1]) * (-1 if parts[5][-1] == "W" else 1)
            tracks.append((sid, yr, parts[3], int(parts[6]), la, lo))
    return tracks

DENSE = None
def densify(tracks):
    pts = []
    for a, b in zip(tracks, tracks[1:]):
        if a[0] != b[0]: continue
        d = km(a[4], a[5], b[4], b[5]); n = max(1, int(d // 10))
        for i in range(n + 1):
            f = i / n
            pts.append((a[0], a[4] + (b[4] - a[4]) * f, a[5] + (b[5] - a[5]) * f, a[3] + (b[3] - a[3]) * f))
    return pts

def hurdat_counts(h, tracks, radius=150):
    global DENSE
    if DENSE is None: DENSE = densify(tracks)
    hu, ts = set(), set()
    for sid, la, lo, wind in DENSE:
        if abs(la - h[3]) > 2 or abs(lo - h[4]) > 2.5: continue
        if km(h[3], h[4], la, lo) <= radius:
            if wind >= 64: hu.add(sid)
            if wind >= 34: ts.add(sid)
    return {"hurricanes_150km_since1950": len(hu), "trop_storms_150km_since1950": len(ts), "hu_ids": sorted(hu)}

def fema(fips):
    q = urllib.parse.urlencode({"$filter": f"fipsStateCode eq '{fips[:2]}' and fipsCountyCode eq '{fips[2:]}' and declarationDate ge '1990-01-01T00:00:00.000z'",
                                "$select": "disasterNumber,incidentType,declarationType,declarationTitle", "$top": "1000"})
    rows = get("https://www.fema.gov/api/open/v2/DisasterDeclarationsSummaries?" + q)["DisasterDeclarationsSummaries"]
    cat = {"HUR": set(), "FLD": set(), "WIN": set()}
    for r in rows:
        if r["declarationType"] != "DR": continue
        it, title = r["incidentType"], (r.get("declarationTitle") or "").upper()
        if it in ("Hurricane", "Tropical Storm", "Typhoon") or "HURRICANE" in title or "TROPICAL STORM" in title: cat["HUR"].add(r["disasterNumber"])
        if it == "Flood" or "FLOOD" in title: cat["FLD"].add(r["disasterNumber"])
        if it in ("Snowstorm", "Severe Ice Storm", "Winter Storm", "Freezing") or "ICE STORM" in title or "SNOW" in title or "BLIZZARD" in title: cat["WIN"].add(r["disasterNumber"])
    return {k: len(v) for k, v in cat.items()}

def main():
    t0 = time.time()
    res = {h[0]: {"id": h[0], "name": h[1], "state": h[2], "lat": h[3], "lon": h[4], "archetype": h[5]} for h in HUBS}
    with ThreadPoolExecutor(6) as ex:
        for h, r in zip(HUBS, ex.map(nws, HUBS)): res[h[0]].update(r)
    print("nws done", round(time.time() - t0)); sys.stdout.flush()
    nri_map, missing_fields = nri([r["fips"] for r in res.values()])
    for r in res.values(): r["nri"] = nri_map.get(r["fips"])
    print("nri done; missing fields:", missing_fields); sys.stdout.flush()
    tracks = hurdat(); print("hurdat points:", len(tracks)); sys.stdout.flush()
    for h in HUBS: res[h[0]].update(hurdat_counts(h, tracks))
    with ThreadPoolExecutor(4) as ex:
        for h, r in zip(HUBS, ex.map(lambda h: fema(res[h[0]]["fips"]), HUBS)): res[h[0]]["fema_decl_since1990"] = r
    print("fema done", round(time.time() - t0)); sys.stdout.flush()
    def g(h):
        try: return ghcn(h)
        except Exception as e: return {"error": repr(e)}
    with ThreadPoolExecutor(4) as ex:
        for h, r in zip(HUBS, ex.map(g, HUBS)):
            res[h[0]]["ghcn"] = r; print("ghcn", h[0], r.get("temp_station", {}).get("id"), r.get("snow_station", {}).get("id"), r.get("error", "")); sys.stdout.flush()
    json.dump(res, open(OUT, "w"), indent=1)
    print("DONE", round(time.time() - t0), "s")

main()
