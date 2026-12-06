"""Sensitivity of hurricane-pass counts to the search radius."""
import json, sys, types
src = open("hubs_probe2.py", encoding="utf-8").read().replace("\nmain()\n", "\n")
m = types.ModuleType("hp"); m.__file__ = __file__; sys.argv = ["x", "unused"]
exec(compile(src, "hubs_probe2.py", "exec"), m.__dict__)
tr = m.hurdat(); dense = m.densify(tr); out = {}
coastal = ["MSY","CHS","TPA","MIA","HOU","ORF","JAX","SAV","BOS","EWR","PHL","BAL","LRD","SAT","ATL","CLT"]
for h in m.HUBS:
    pass
    row = {}
    for rad in (50, 75, 100, 150):
        hu, ts = set(), set()
        for sid, la, lo, w in dense:
            if abs(la - h[3]) > 2 or abs(lo - h[4]) > 2.5: continue
            if m.km(h[3], h[4], la, lo) <= rad:
                if w >= 64: hu.add(sid)
                if w >= 34: ts.add(sid)
        row[rad] = (len(hu), len(ts))
    out[h[0]] = row; print(h[0], row)
json.dump(out, open("hur_sensitivity.json", "w"))
