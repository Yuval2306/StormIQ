"""Strategic risk scoring prototype (methodology v1 draft) over the 40-hub probe data.
Research prototype only; the production version will live in the backend with tests."""
import json, sys, random, statistics as st

R = json.load(open(sys.argv[1]))
YEARS_HURDAT = 2025 - 1950 + 1      # 76 seasons
YEARS_FEMA = 2026 - 1990            # 36 years

def lin(v, lo, hi):
    return None if v is None else max(0.0, min(100.0, 100.0 * (v - lo) / (hi - lo)))

# indicator: (key, weight, kind) kind: obs = observed point data, model = county-level modeled (NRI), admin = declarations
def indicators(h):
    g, n, f = h.get("ghcn", {}), h.get("nri") or {}, h.get("fema_decl_since1990", {})
    tmax35 = g.get("days_tmax_le35")
    snow_struct_zero = g.get("snow_days_ge6") is None and tmax35 is not None and tmax35 < 0.5
    def snow(k):
        if g.get(k) is not None: return g[k], ("obs" if g.get("snow_quality") == "full" else "obs_partial")
        if snow_struct_zero: return 0.0, "inferred"
        return None, "missing"
    def nri(k, na_ok=False):
        v = n.get(k)
        return (v, "model") if v is not None else (None, "n/a" if na_ok else "missing")
    out = {}
    out["HUR"] = [
        ("Hurricane-force passes ≤100 km / decade", 0.40, lin(h["hurricanes_100km_since1950"] / YEARS_HURDAT * 10, 0, 2), "obs"),
        ("Tropical-storm-force passes ≤150 km / decade", 0.20, lin(h["trop_storms_150km_since1950"] / YEARS_HURDAT * 10, 0, 6), "obs"),
        ("FEMA hurricane/tropical major disasters / decade", 0.15, lin(f.get("HUR", 0) / YEARS_FEMA * 10, 0, 5), "admin"),
        ("NRI hurricane loss-rate percentile", 0.25, *nri("HRCN_ALR_NPCTL")),
    ]
    v, k = nri("CFLD_ALR_NPCTL", na_ok=True)
    def obs(key, lo, hi):
        return (lin(g.get(key), lo, hi), "obs") if g.get(key) is not None else (None, "missing")
    # v1: NRI inland-flood *frequency* dropped (county-size biased: PHX/Maricopa = 100); replaced by observed heavy rain
    out["FLD"] = [
        ("Heavy-rain days (>=2 in) / yr", 0.30, *obs("prcp_days_ge2", 0, 6)),
        ("Mean annual max 1-day rain (in)", 0.15, *obs("prcp_annual_max_1day_in", 1, 5)),
        ("NRI inland-flood loss-rate percentile", 0.20, *nri("IFLD_ALR_NPCTL")),
        ("NRI coastal-flood loss-rate percentile", 0.15, v, k),
        ("FEMA flood major disasters / decade", 0.20, lin(f.get("FLD", 0) / YEARS_FEMA * 10, 0, 4), "admin"),
    ]
    s6, k6 = snow("snow_days_ge6"); s2, k2 = snow("snow_days_ge2"); sa, ka = snow("snow_annual_in")
    out["WIN"] = [
        ("Heavy-snow days (>=6 in) / yr", 0.25, lin(s6, 0, 4), k6),
        ("Snow days (>=2 in) / yr", 0.15, lin(s2, 0, 15), k2),
        ("Mean annual snowfall (in)", 0.20, lin(sa, 0, 80), ka),
        ("NRI ice-storm frequency (events/yr)", 0.20, lin(n.get("ISTM_AFREQ"), 0, 3), "model" if n.get("ISTM_AFREQ") is not None else "missing"),
        ("FEMA winter major disasters / decade", 0.10, lin(f.get("WIN", 0) / YEARS_FEMA * 10, 0, 3), "admin"),
        ("NRI winter-weather frequency (events/yr, county-size biased)", 0.10, lin(n.get("WNTW_AFREQ"), 0, 30), "model" if n.get("WNTW_AFREQ") is not None else "missing"),
    ]
    out["HEAT"] = [
        ("Days ≥100°F / yr", 0.50, lin(g.get("days_ge100"), 0, 60), "obs" if g.get("days_ge100") is not None else "missing"),
        ("Days ≥95°F / yr", 0.30, lin(g.get("days_ge95"), 0, 120), "obs" if g.get("days_ge95") is not None else "missing"),
        ("NRI heat-wave frequency (event-days/yr, locally relative)", 0.20, lin(n.get("HWAV_AFREQ"), 0, 25), "model" if n.get("HWAV_AFREQ") is not None else "missing"),
    ]
    out["COLD"] = [
        ("Days ≤10°F / yr", 0.50, lin(g.get("days_le10"), 0, 40), "obs" if g.get("days_le10") is not None else "missing"),
        ("Days ≤0°F / yr", 0.30, lin(g.get("days_le0"), 0, 15), "obs" if g.get("days_le0") is not None else "missing"),
        ("NRI cold-wave frequency (event-days/yr, locally relative)", 0.20, lin(n.get("CWAV_AFREQ"), 0, 10), "model" if n.get("CWAV_AFREQ") is not None else "missing"),
    ]
    return out

def hazard(inds):
    applicable = [i for i in inds if i[3] != "n/a"]
    avail = [i for i in applicable if i[2] is not None]
    wt = sum(i[1] for i in applicable); wa = sum(i[1] for i in avail)
    coverage = wa / wt if wt else 0
    if coverage < 0.5:
        return {"score": None, "coverage": round(coverage, 2), "confidence": "insufficient"}
    score = sum(i[1] * i[2] for i in avail) / wa
    loo = []
    for j in range(len(avail)):
        rest = avail[:j] + avail[j + 1:]
        if rest: loo.append(sum(i[1] * i[2] for i in rest) / sum(i[1] for i in rest))
    spread = max(i[2] for i in avail) - min(i[2] for i in avail)
    lvl = 2 if coverage >= 0.85 else 1 if coverage >= 0.6 else 0
    if any(i[3] in ("obs_partial", "inferred") for i in avail): lvl = min(lvl, 1)
    ob = [i for i in avail if i[3] in ("obs", "obs_partial", "inferred")]; ot = [i for i in avail if i not in ob]
    disagree = None
    if ob and ot:
        mo = sum(i[1] * i[2] for i in ob) / sum(i[1] for i in ob); mt = sum(i[1] * i[2] for i in ot) / sum(i[1] for i in ot)
        disagree = round(abs(mo - mt))
        if disagree > 40: lvl -= 1
    conf = ["low", "medium", "high"][max(0, lvl)]
    return {"score": round(score, 1), "range": [round(min(loo + [score]), 1), round(max(loo + [score]), 1)],
            "coverage": round(coverage, 2), "spread": round(spread), "disagree": disagree, "confidence": conf,
            "kinds": sorted({i[3] for i in avail})}

def band(s):
    return "n/a" if s is None else ["Very Low", "Low", "Moderate", "High", "Very High"][min(4, int(s // 20))]

def composite(hz, w, p):
    items = [(w[k], hz[k]["score"]) for k in w if hz[k]["score"] is not None]
    tw = sum(a for a, _ in items)
    if p == "max": return max(s for _, s in items)
    return (sum(a * s ** p for a, s in items) / tw) ** (1 / p)

W_DEFAULT = {"HUR": 0.30, "FLD": 0.25, "WIN": 0.25, "TMP": 0.20}
res = {}
for hid, h in R.items():
    ind = indicators(h)
    hz = {k: hazard(v) for k, v in ind.items()}
    heat, cold = hz.pop("HEAT"), hz.pop("COLD")
    tmp = heat if (heat["score"] or 0) >= (cold["score"] or 0) else cold
    hz["TMP"] = {**tmp, "heat": heat["score"], "cold": cold["score"], "driver": "heat" if tmp is heat else "cold"}
    res[hid] = {"name": h["name"], "hz": hz, "ind": ind}
    for p in (1, 2, 3, "max"):
        res[hid][f"c{p}"] = round(composite(hz, W_DEFAULT, p), 1)

print("PER-HUB HAZARD SCORES (0-100) [confidence]  and composites (p=1 mean, p=2, p=3, max)")
print(f"{'hub':4} {'HUR':>12} {'FLD':>12} {'WIN':>12} {'TMP(drv)':>16}   c1    c2    c3   max")
for hid, r in sorted(res.items(), key=lambda x: -x[1]["c2"]):
    hz = r["hz"]
    def fmt(k):
        s = hz[k]["score"]; return f"{'—' if s is None else f'{s:5.1f}'}[{hz[k]['confidence'][0]}]"
    print(f"{hid:4} {fmt('HUR'):>12} {fmt('FLD'):>12} {fmt('WIN'):>12} {fmt('TMP'):>11}({hz['TMP']['driver'][0]})   {r['c1']:5.1f} {r['c2']:5.1f} {r['c3']:5.1f} {r['cmax']:5.1f}")

for k in ("HUR", "FLD", "WIN", "TMP"):
    top = sorted(res, key=lambda x: -(res[x]["hz"][k]["score"] or -1))
    print(f"{k} top5: {top[:5]}  bottom5: {top[-5:]}")

# weight-perturbation rank stability (Dirichlet around defaults), p=2
random.seed(7)
ranks = {h: [] for h in res}
for _ in range(2000):
    g = {k: random.gammavariate(20 * v, 1) for k, v in W_DEFAULT.items()}
    t = sum(g.values()); w = {k: v / t for k, v in g.items()}
    order = sorted(res, key=lambda h: -composite(res[h]["hz"], w, 2))
    for i, h in enumerate(order): ranks[h].append(i + 1)
print("\nRANK STABILITY under weight perturbation (p=2): hub base_rank [p5-p95]")
base = sorted(res, key=lambda h: -res[h]["c2"])
for i, h in enumerate(base):
    q = sorted(ranks[h]); print(f"  {i+1:2d} {h} [{q[100]}-{q[1899]}]", end="\n" if (i + 1) % 4 == 0 else "")
print("\nLOW/INSUFFICIENT CONFIDENCE:", [(h, k, res[h]["hz"][k]["confidence"], res[h]["hz"][k]["coverage"]) for h in res for k in res[h]["hz"] if res[h]["hz"][k]["confidence"] in ("low", "insufficient", "medium")])
print("STRUCTURAL/INFERRED SNOW:", [h for h in res if any(i[3] == "inferred" for i in res[h]["ind"]["WIN"])])
print("MISSING SNOW OBS:", [h for h in res if any(i[3] == "missing" for i in res[h]["ind"]["WIN"][:2])])
json.dump(res, open(sys.argv[2], "w"), indent=1, default=str)
