"""Map a frozen research-probe snapshot (research/probes/hubs_probe2.py output)
to scoring inputs. Production ingestion will write the same indicator keys to
Postgres; the engine does not care where inputs come from."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from app.scoring.engine import InputValue, Status

HURDAT_SEASONS = 2025 - 1950 + 1                  # 76 seasons in the snapshot
FEMA_START = date(1990, 1, 1)
SNOW_ZERO_MAX_COLD_DAYS = 0.5                     # < 0.5 days/yr with max temp ≤ 35°F → snow is structurally ~0


def per_decade(count: float, years: float) -> float:
    return count / years * 10


def hub_inputs(h: dict, as_of: date) -> dict[str, InputValue]:
    g = h.get("ghcn") or {}
    n = h.get("nri") or {}
    f = h.get("fema_decl_since1990") or {}
    fema_years = (as_of - FEMA_START).days / 365.25
    ok = InputValue.ok

    def nri_na(key: str) -> InputValue:
        # NRI leaves a hazard null where it does not model it for that county
        # (no hurricane inland, no coastal flood away from coasts, no recorded ice storms).
        v = n.get(key)
        return InputValue(v, Status.OK) if v is not None else InputValue(None, Status.NA)

    def snow(key: str) -> InputValue:
        if g.get(key) is not None:
            return InputValue(g[key], Status.OK if g.get("snow_quality") == "full" else Status.PARTIAL)
        if g.get("days_tmax_le35") is not None and g["days_tmax_le35"] < SNOW_ZERO_MAX_COLD_DAYS:
            return InputValue(0.0, Status.INFERRED)
        return InputValue(None, Status.MISSING)

    return {
        "hu_passes_100km": ok(per_decade(h["hurricanes_100km_since1950"], HURDAT_SEASONS)),
        "ts_passes_100km": ok(per_decade(h["trop_storms_100km_since1950"], HURDAT_SEASONS)),
        "fema_hur_dr": ok(per_decade(f.get("HUR", 0), fema_years)),
        "nri_hrcn_alr_pctl": nri_na("HRCN_ALR_NPCTL"),
        "rain_days_ge2in": ok(g.get("prcp_days_ge2")),
        "rain_max_1day_in": ok(g.get("prcp_annual_max_1day_in")),
        "nri_ifld_alr_pctl": ok(n.get("IFLD_ALR_NPCTL")),
        "nri_cfld_alr_pctl": nri_na("CFLD_ALR_NPCTL"),
        "fema_fld_dr": ok(per_decade(f.get("FLD", 0), fema_years)),
        "snow_days_ge6in": snow("snow_days_ge6"),
        "snow_days_ge2in": snow("snow_days_ge2"),
        "snow_annual_in": snow("snow_annual_in"),
        "nri_istm_afreq": nri_na("ISTM_AFREQ"),
        "fema_win_dr": ok(per_decade(f.get("WIN", 0), fema_years)),
        "days_ge100f": ok(g.get("days_ge100")),
        "days_ge95f": ok(g.get("days_ge95")),
        "days_le10f": ok(g.get("days_le10")),
        "days_le0f": ok(g.get("days_le0")),
    }


def load_snapshot(path: Path, as_of: date) -> dict[str, dict[str, InputValue]]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {hid: hub_inputs(h, as_of) for hid, h in raw.items()}
