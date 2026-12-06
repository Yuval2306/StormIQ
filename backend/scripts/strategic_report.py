"""Print a full scoring report for the frozen snapshot (dev tool)."""
import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).parents[1]))
import sys
from datetime import date
from pathlib import Path
from app.ingest.snapshot import load_snapshot
from app.scoring.engine import score_hub, rank, rank_stability
from app.scoring.methodology import WEIGHT_PRESETS, Hazard, BY_HAZARD
from app.scoring.engine import linear

inp = load_snapshot(Path(__file__).parents[1] / Path("data/snapshots/hubs_probe_2026-12-06.json"), date(2026, 12, 6))
W = WEIGHT_PRESETS["default"]
res = {h: score_hub(h, i, W) for h, i in inp.items()}
cf = lambda s: s.confidence[0] if s.score is not None else "-"
print(f"{'hub':4} " + " ".join(f"{h.value:>9}" for h in Hazard) + "  composite [range]   band")
for r in sorted(res.values(), key=lambda r: -r.composite):
    print(f"{r.hub_id:4} " + " ".join(f"{(r.hazards[h].score if r.hazards[h].score is not None else float('nan')):6.1f}[{cf(r.hazards[h])}]" for h in Hazard)
          + f"  {r.composite:5.1f} [{r.composite_range[0]:.0f}-{r.composite_range[1]:.0f}]  {r.composite_band}")
for h in Hazard:
    rk = rank({k: r.hazards[h].score for k, r in res.items()})
    print(f"{h.value:4} top5 {[e.hub_id for e in rk[:5]]} bottom5 {[e.hub_id for e in rk[-5:]]}")
print("\nSATURATION (raw value beyond the 100 anchor):")
for h in Hazard:
    for ind in BY_HAZARD[h]:
        sat = [(k, round(inp[k][ind.key].value, 2)) for k in inp if inp[k][ind.key].value is not None and inp[k][ind.key].value >= ind.hi]
        if sat: print(f"  {ind.key:20} hi={ind.hi}: {sat}")
print("\nCAVEATS / non-high confidence:")
for k, r in res.items():
    for h, s in r.hazards.items():
        if s.confidence != "high" or s.caveats:
            print(f"  {k} {h.value:4} {s.confidence:6} cov={s.coverage} dis={s.disagreement} {[c.value for c in s.caveats]}")
stab = rank_stability(res, W)
comp = rank({k: r.composite for k, r in res.items()})
print("\nCOMPOSITE RANK [p5-p95 under weight perturbation] (tied_with):")
for e in comp:
    print(f"  {e.rank:2} {e.hub_id} {e.score:5.1f} [{stab[e.hub_id][0]}-{stab[e.hub_id][1]}] {e.tied_with}")
