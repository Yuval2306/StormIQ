"""Always-on scheduler (Railway worker service): polls NWS every 10 minutes,
updates operational levels, emails new notifications, and once per UTC day
refreshes the recent daily weather observations (decision D-46).

Usage:  uv run python -m app.worker
"""
from __future__ import annotations

import logging
import time
from datetime import UTC, date, datetime

from app.history.weather import refresh as refresh_weather
from app.notify import send_pending
from app.operational.poller import poll_once
from app.strategic_alerts import check_band_changes

POLL_SECONDS = 600
WEATHER_RETRY_SECONDS = 3600  # after a failed refresh (e.g. NCEI down), wait this long before trying again
log = logging.getLogger("stormiq.worker")


def run_forever() -> None:
    weather_day: date | None = None
    weather_failed_at = -float("inf")
    strategic_day: date | None = None
    while True:
        started = time.monotonic()
        try:
            poll_once()
            n = send_pending()
            if n:
                log.info("emailed %d notifications", n)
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


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    run_forever()
