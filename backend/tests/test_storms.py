import json

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.storms import StormDataError, UnknownHubError, shared_storms, storm_history, storm_tracks

SNAPSHOT = json.loads(get_settings().snapshot_path.read_text(encoding="utf-8"))


def test_all_40_hubs_reproduce_snapshot_counts():
    assert len(SNAPSHOT) == 40
    for hid, h in SNAPSHOT.items():
        d = storm_history(hid)
        # counted from the per-storm flags, not from stored totals
        hu = sum(s["hurricane_force"] for s in d["storms"])
        ts = sum(s["ts_force"] for s in d["storms"])
        assert (hu, ts) == (h["hurricanes_100km_since1950"], h["trop_storms_100km_since1950"]), hid
        assert (d["hurricane_force_count"], d["ts_force_count"]) == (hu, ts)
        assert d["storms_within_radius"] == len(d["storms"])


def test_history_rows_are_consistent_and_newest_first():
    d = storm_history("tpa")
    assert d["hub_id"] == "TPA" and d["radius_km"] == 100 and d["since_year"] == 1950 and d["informational_only"]
    starts = [s["start"] for s in d["storms"]]
    assert starts == sorted(starts, reverse=True)
    for s in d["storms"]:
        assert s["min_distance_km"] <= 100
        assert not s["hurricane_force"] or s["ts_force"]
        if s["max_wind_kt"] is not None and not s["wind_missing"]:
            assert (s["max_wind_kt"] >= 64, s["max_wind_kt"] >= 34) == (s["hurricane_force"], s["ts_force"])
            assert s["category"].startswith("CAT") == s["hurricane_force"]
    assert "MILTON" in {s["name"] for s in d["storms"] if s["hurricane_force"]}


def test_tracks_are_geojson():
    t = storm_tracks("TPA")
    assert t["type"] == "FeatureCollection"
    assert [f["id"] for f in t["features"]] == [s["storm_id"] for s in storm_history("TPA")["storms"]]
    for f in t["features"]:
        coords = f["geometry"]["coordinates"]
        assert f["geometry"]["type"] == "LineString" and len(coords) >= 2
        assert len(f["properties"]["winds_kt"]) == len(coords)
        assert all(-180 <= lon <= 180 and -90 <= lat <= 90 for lon, lat in coords)
    milton = next(f for f in t["features"] if f["properties"]["name"] == "MILTON")
    assert any(-83.5 < lon < -81.5 and 27 < lat < 29 for lon, lat in milton["geometry"]["coordinates"])  # [lon, lat]


def test_shared_is_symmetric_and_jax_sav_share():
    ab = shared_storms(["JAX", "SAV"])["pairs"][0]
    ba = shared_storms(["SAV", "JAX"])["pairs"][0]
    for k in ("shared_hurricane_force", "shared_ts_force", "share", "share_denominator", "share_ts_force"):
        assert ab[k] == ba[k], k
    assert [s["storm_id"] for s in ab["shared_storms"]] == [s["storm_id"] for s in ba["shared_storms"]]
    assert ab["shared_ts_force"] >= 1 and ab["shared_hurricane_force"] >= 1
    assert ab["share_denominator"] == min(SNAPSHOT["JAX"]["hurricanes_100km_since1950"],
                                          SNAPSHOT["SAV"]["hurricanes_100km_since1950"])
    assert ab["share"] == round(ab["shared_hurricane_force"] / ab["share_denominator"], 3)


def test_shared_many_hubs_all_pairs_symmetric():
    ids = ["MIA", "TPA", "JAX", "SAV", "CHS", "DEN"]
    fwd = {tuple(sorted(p["hubs"])): p for p in shared_storms(ids)["pairs"]}
    rev = {tuple(sorted(p["hubs"])): p for p in shared_storms(ids[::-1])["pairs"]}
    assert len(fwd) == 15 and fwd.keys() == rev.keys()
    for k, p in fwd.items():
        assert (p["shared_hurricane_force"], p["shared_ts_force"], p["share"]) == \
               (rev[k]["shared_hurricane_force"], rev[k]["shared_ts_force"], rev[k]["share"])
        assert p["shared_hurricane_force"] <= p["shared_ts_force"]
    assert fwd[("DEN", "MIA")]["share"] is None  # Denver has no hurricane-force storms


def test_bad_hub_ids_raise_clear_errors():
    with pytest.raises(UnknownHubError, match="Unknown hub id.*ZZZ"):
        storm_history("ZZZ")
    with pytest.raises(UnknownHubError, match="ZZZ"):
        storm_tracks("ZZZ")
    with pytest.raises(UnknownHubError, match="ZZZ"):
        shared_storms(["JAX", "ZZZ"])
    with pytest.raises(StormDataError, match="2 to 6"):
        shared_storms(["JAX"])
    with pytest.raises(StormDataError, match="2 to 6"):
        shared_storms(["MIA", "TPA", "JAX", "SAV", "CHS", "ORF", "EWR"])
    with pytest.raises(StormDataError, match="Duplicate"):
        shared_storms(["JAX", "jax"])
    with pytest.raises(StormDataError):
        shared_storms("JAX,SAV")  # type: ignore[arg-type]


def test_cached_data_is_not_mutated_by_callers():
    storm_history("MIA")["storms"].clear()
    storm_tracks("MIA")["features"][0]["properties"]["name"] = "X"
    assert storm_history("MIA")["storms"] and storm_tracks("MIA")["features"][0]["properties"]["name"] != "X"


def test_api_routes():
    from app.main import create_app
    c = TestClient(create_app())
    d = c.get("/api/storms/shared?hubs=jax,SAV").json()
    assert d["hubs"] == ["JAX", "SAV"] and d["pairs"][0]["shared_ts_force"] >= 1
    assert c.get("/api/storms/shared?hubs=JAX,ZZZ").status_code == 404
    assert c.get("/api/storms/shared?hubs=JAX").status_code == 422
    assert c.get("/api/storms/shared").status_code == 422
    h = c.get("/api/storms/TPA").json()
    assert h["history"]["hurricane_force_count"] == 8 and h["tracks"]["type"] == "FeatureCollection"
    assert c.get("/api/storms/ZZZ").status_code == 404


def test_api_requires_session(monkeypatch):
    from pydantic import SecretStr

    from app.main import create_app
    monkeypatch.setattr(get_settings(), "app_password", SecretStr("test-pass"))
    c = TestClient(create_app())
    assert c.get("/api/storms/TPA").status_code == 401
    assert c.get("/api/storms/shared?hubs=JAX,SAV").status_code == 401
