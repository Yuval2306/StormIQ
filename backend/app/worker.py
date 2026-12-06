"""Scheduled work: poll NWS every 10 minutes, update operational levels, email new
notifications, and once per UTC day refresh the recent daily weather observations
(decision D-46) and check the long-term bands for changes.

In production (serverless, D-57) nothing runs forever: cron-job.org calls
POST /api/internal/poll (poll_and_notify) and a GitHub Actions schedule runs
`python -m app.worker --daily`. Locally, or on any always-on host, the loop does both.

Usage:  uv run python -m app.worker            # loop forever
        uv run python -m app.worker --poll     # one poll + emails, then exit
        uv run python -m app.worker --daily    # weather refresh + band check + emails, then exit
"""
from __future__ import annotations

import argparse
import logging
import sys
import time
from datetime import UTC, date, datetime

from app.history.weather import refresh as refresh_weather
from app.notify import send_pending
from app.operational.poller import poll_once
from app.strategic_alerts import check_band_changes

POLL_SECONDS = 600
WEATHER_RETRY_SECONDS = 3600  # after a failed refresh (e.g. NCEI down), wait this long before trying again
log = logging.getLogger("stormiq.worker")


def poll_and_notify() -> dict:
    """One poll: NWS alerts -> operational levels -> notifications, then email what is pending."""
    created = poll_once()
    emailed = send_pending()
    if emailed:
        log.info("emailed %d notifications", emailed)
    return {"notifications": len(created), "emailed": emailed}


def daily() -> dict:
    """Once-a-day work. Both steps run even if the first fails; any failure is re-raised at the end."""
    out: dict = {}
    errors: list[str] = []
    try:
        stats = refresh_weather(days=45)  # NOAA adds and revises recent days; re-running is harmless (upsert)
        out["weather_rows"], out["weather_stations"] = sum(stats.values()), len(stats)
        log.info("weather history refreshed: %d rows from %d stations", out["weather_rows"], out["weather_stations"])
    except Exception:
        log.exception("weather history refresh failed")
        errors.append("weather refresh")
    try:  # long-term band changes after a data refresh; a no-op when the inputs haven't changed
        changed = check_band_changes()
        out["band_changes"] = len(changed)
        out["emailed"] = send_pending() if changed else 0
    except Exception:
        log.exception("strategic band check failed")
        errors.append("band check")
    if errors:
        raise RuntimeError(f"daily job failed: {', '.join(errors)}")
    return out


def run_forever() -> None:
    weather_day: date | None = None
    weather_failed_at = -float("inf")
    strategic_day: date | None = None
    while True:
        started = time.monotonic()
        try:
            poll_and_notify()
        except Exception:  # keep the scheduler alive; the next poll retries
            log.exception("poll failed")
        today = datetime.now(UTC).date()
        if weather_day != today and time.monotonic() - weather_failed_at >= WEATHER_RETRY_SECONDS:
            try:
                stats = refresh_weather(days=45)  # NOAA adds and revises recent days
                log.info("weather history refreshed: %d rows from %d stations", sum(stats.values()), len(stats))
                weather_day = today
            except Exception:  # retried hourly until it succeeds for the day; alert polling keeps running
                weather_failed_at = time.monotonic()
                log.exception("weather history refresh failed")
        if strategic_day != today:
            try:  # long-term band changes after a data refresh; a no-op when the inputs haven't changed
                if check_band_changes():
                    send_pending()
                strategic_day = today
            except Exception:
                log.exception("strategic band check failed")
        time.sleep(max(5.0, POLL_SECONDS - (time.monotonic() - started)))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m app.worker", description=__doc__.splitlines()[0])
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--poll", action="store_true", help="one NWS poll and the emails it causes, then exit")
    mode.add_argument("--daily", action="store_true", help="weather refresh and long-term band check, then exit")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    if args.poll:
        log.info("poll: %s", poll_and_notify())
    elif args.daily:
        log.info("daily: %s", daily())
    else:
        run_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
