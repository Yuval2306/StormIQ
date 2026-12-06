"""Serverless deployment pieces: pooler settings, worker mode, the cron endpoint and the one-shot worker."""
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app import worker
from app.config import Settings, get_settings
from app.db import engine_kwargs


def test_engine_kwargs_per_database():
    assert engine_kwargs("sqlite:///x.db")["connect_args"] == {"check_same_thread": False}
    session = engine_kwargs("postgresql+psycopg://user:<password>@aws-0-us-east-1.pooler.supabase.com:5432/postgres")
    assert session == {"pool_pre_ping": True}
    tx = engine_kwargs("postgresql+psycopg://user:<password>@aws-0-us-east-1.pooler.supabase.com:6543/postgres")
    assert tx["connect_args"] == {"prepare_threshold": None} and tx["pool_size"] <= 3 and tx["pool_pre_ping"]


@pytest.fixture
def fresh_settings(monkeypatch):
    """get_settings() with a clean cache; the cache is restored for the other tests."""
    get_settings.cache_clear()
    yield monkeypatch
    get_settings.cache_clear()


def test_worker_mode_needs_only_the_database(fresh_settings):
    fresh_settings.setenv("ENVIRONMENT", "worker")
    fresh_settings.delenv("APP_PASSWORD", raising=False)
    fresh_settings.delenv("SESSION_SECRET", raising=False)
    assert get_settings().environment == "worker"  # DATABASE_URL is set by conftest
    get_settings.cache_clear()
    fresh_settings.delenv("DATABASE_URL")
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        get_settings()


def test_worker_mode_never_serves_the_api(fresh_settings):
    from app.main import create_app  # import first: the module builds an app at import time (and caches settings)
    fresh_settings.setenv("ENVIRONMENT", "worker")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="worker"):
        create_app()


def test_production_still_fails_closed(fresh_settings):
    fresh_settings.setenv("ENVIRONMENT", "production")
    fresh_settings.delenv("APP_PASSWORD", raising=False)
    with pytest.raises(RuntimeError, match="APP_PASSWORD"):
        get_settings()


def test_settings_default_has_no_cron_secret():
    assert Settings(_env_file=None).cron_secret is None


@pytest.fixture
def cron(monkeypatch):
    calls = []
    monkeypatch.setattr(worker, "poll_once", lambda: calls.append("poll") or [object()])
    monkeypatch.setattr(worker, "send_pending", lambda: calls.append("send") or 0)
    from app.main import create_app
    return TestClient(create_app()), calls, monkeypatch


def test_poll_endpoint_is_off_without_a_secret(cron):
    client, calls, _ = cron
    assert client.post("/api/internal/poll").status_code == 404
    assert calls == []


def test_poll_endpoint_checks_the_secret(cron):
    client, calls, mp = cron
    mp.setattr(get_settings(), "cron_secret", SecretStr("s3cret"))
    assert client.post("/api/internal/poll").status_code == 401
    assert client.post("/api/internal/poll", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.post("/api/internal/poll", headers={"Authorization": "s3cret"}).status_code == 401
    assert calls == []
    r = client.post("/api/internal/poll", headers={"Authorization": "Bearer s3cret"})
    assert r.status_code == 200 and r.json() == {"notifications": 1, "emailed": 0}
    assert client.get("/api/internal/poll", headers={"Authorization": "Bearer s3cret"}).status_code == 200
    assert calls == ["poll", "send", "poll", "send"]


def test_poll_endpoint_ignores_the_login_gate(cron):
    client, _, mp = cron
    s = get_settings()
    mp.setattr(s, "app_password", SecretStr("test-pass"))
    mp.setattr(s, "cron_secret", SecretStr("s3cret"))
    assert client.post("/api/internal/poll", headers={"Authorization": "Bearer s3cret"}).status_code == 200


def test_daily_runs_both_steps_and_reports_failure(monkeypatch):
    calls = []

    def broken(days):
        calls.append(("weather", days))
        raise OSError("NCEI down")

    monkeypatch.setattr(worker, "refresh_weather", broken)
    monkeypatch.setattr(worker, "check_band_changes", lambda: calls.append("bands") or [])
    with pytest.raises(RuntimeError, match="weather refresh"):
        worker.daily()
    assert calls == [("weather", 45), "bands"]  # the band check still ran


def test_daily_cli_success(monkeypatch):
    monkeypatch.setattr(worker, "refresh_weather", lambda days: {"USW1": 45, "USW2": 40})
    monkeypatch.setattr(worker, "check_band_changes", lambda: [object()])
    monkeypatch.setattr(worker, "send_pending", lambda: 1)
    assert worker.daily() == {"weather_rows": 85, "weather_stations": 2, "band_changes": 1, "emailed": 1}
    assert worker.main(["--daily"]) == 0


def test_poll_cli(monkeypatch):
    monkeypatch.setattr(worker, "poll_once", list)
    monkeypatch.setattr(worker, "send_pending", lambda: 0)
    assert worker.main(["--poll"]) == 0
