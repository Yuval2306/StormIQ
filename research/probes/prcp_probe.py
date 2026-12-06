"""Add observed heavy-precipitation indicators (GHCN-D PRCP) to the hub probe results."""
import json, sys, types
src = open("hubs_probe2.py", encoding="utf-8").read().replace("\nmain()\n", "\n")
m = types.ModuleType("hp"); m.__file__ = __file__; sys.argv = ["x", "unused"]
exec(compile(src, "hubs_probe2.py", "exec"), m.__dict__)
from concurrent.futures import ThreadPoolExecutor
R = json.load(open(sys.argv_in if False else "hubs_result2.json"))

def prcp(h):
    sid, name, dist, comp, rows, tried = m.pick_station(h[3], h[4], "PRCP")
    out = {"prcp_station": {"id": sid, "name": name, "km": dist, "completeness": round(comp, 3), "tried": tried}}
    if not sid: return out
    yrs = {}
    for r in rows:
        if r.get("PRCP") in (None, ""): continue
        a = yrs.setdefault(r["DATE"][:4], [0, 0, 0.0, 0]); p = float(r["PRCP"])
        a[0] += p >= 2.0; a[1] += p >= 1.0; a[2] = max(a[2], p); a[3] += 1
    valid = [v for v in yrs.values() if v[3] >= 329]
    out["prcp_valid_years"] = len(valid)
    if len(valid) >= m.MIN_VALID_YEARS:
        out["prcp_days_ge2"] = round(sum(v[0] for v in valid) / len(valid), 2)
        out["prcp_days_ge1"] = round(sum(v[1] for v in valid) / len(valid), 1)
        out["prcp_annual_max_1day_in"] = round(sum(v[2] for v in valid) / len(valid), 2)
    return out

with ThreadPoolExecutor(6) as ex:
    for h, o in zip(m.HUBS, ex.map(prcp, m.HUBS)):
        R[h[0]].setdefault("ghcn", {}).update(o)
        print(h[0], o["prcp_station"]["id"], o.get("prcp_days_ge2"), o.get("prcp_annual_max_1day_in"))
json.dump(R, open("hubs_result2.json", "w"), indent=1)
