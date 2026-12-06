import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import get_settings


@pytest.fixture
def client():
    from app.main import create_app
    return TestClient(create_app())


@pytest.fixture
def gated(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "app_password", SecretStr("test-pass"))
    from app.main import create_app
    return TestClient(create_app())


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_strategic_list_is_ranked(client):
    d = client.get("/api/strategic").json()
    assert len(d["hubs"]) == 40 and d["schema_version"] == "1"
    ranks = [h["rank"] for h in d["hubs"]]
    assert ranks == sorted(ranks)
    assert set(d["hubs"][0]["hazards"]) == {"HUR", "FLD", "WIN", "HEAT", "COLD"}


def test_hub_detail_has_contributions(client):
    d = client.get("/api/strategic/buf").json()["hubs"][0]
    assert d["hub"]["id"] == "BUF" and d["hazards"]["WIN"]["contributions"]


def test_custom_weights_and_errors(client):
    assert client.get("/api/strategic?weights=HUR:1,FLD:0,WIN:0,HEAT:0,COLD:0").json()["hubs"][0]["hub"]["id"] == "MSY"
    assert client.get("/api/strategic?weights=XYZ:1").status_code == 422
    assert client.get("/api/strategic?preset=nope").status_code == 422
    assert client.get("/api/strategic/ZZZ").status_code == 404


def test_gate(gated):
    assert gated.get("/api/strategic").status_code == 401
    assert gated.post("/api/auth/login", json={"password": "wrong"}).status_code == 401
    assert gated.post("/api/auth/login", json={"password": "test-pass"}).status_code == 204
    assert gated.get("/api/strategic").status_code == 200
    assert gated.get("/health").status_code == 200
