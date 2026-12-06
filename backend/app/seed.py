"""Load hubs and the strategic input snapshot into the database (idempotent).

Usage:  uv run python -m app.seed
"""
from __future__ import annotations

import csv
import json
from datetime import date

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import session_scope
from app.ingest.snapshot import hub_inputs
from app.models import Hub, StrategicInput


def seed_hubs(s: Session) -> int:
    cfg = get_settings()
    snap = json.loads(cfg.snapshot_path.read_text(encoding="utf-8"))
    n = 0
    with open(cfg.hubs_csv, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            p = snap.get(r["id"], {})
            s.merge(Hub(id=r["id"], name_en=r["name_en"], name_he=r["name_he"], state=r["state"], region=r["region"],
                        lat=float(r["lat"]), lon=float(r["lon"]), is_port=r["is_port"] == "1",
                        county_fips=r["county_fips"], county=r["county"], nws_zone=p.get("zone_ugc"),
                        nws_county=p.get("county_ugc"), nws_office=p.get("cwa"), notes_en=r["notes_en"]))
            n += 1
    return n


def seed_strategic_inputs(s: Session) -> int:
    cfg = get_settings()
    as_of = date.fromisoformat(cfg.snapshot_as_of)
    snap = json.loads(cfg.snapshot_path.read_text(encoding="utf-8"))
    s.execute(delete(StrategicInput).where(StrategicInput.data_as_of == as_of))
    n = 0
    for hub_id, raw in snap.items():
        for key, iv in hub_inputs(raw, as_of).items():
            s.add(StrategicInput(hub_id=hub_id, indicator=key, data_as_of=as_of, value=iv.value, status=iv.status.value))
            n += 1
    return n


def main() -> None:
    with session_scope() as s:
        h = seed_hubs(s)
        s.flush()
        i = seed_strategic_inputs(s)
    print(f"seeded {h} hubs, {i} strategic inputs")


if __name__ == "__main__":
    main()
