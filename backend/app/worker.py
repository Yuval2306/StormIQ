"""Always-on scheduler (Railway worker service): polls NWS every 10 minutes,
updates operational levels, and emails new notifications.

Usage:  uv run python -m app.worker
"""
from __future__ import annotations

import logging
import time

from app.notify import send_pending
from app.operational.poller import poll_once

POLL_SECONDS = 600
log = logging.getLogger("stormiq.worker")


def run_forever() -> None:
    while True:
        started = time.monotonic()
        try:
            poll_once()
            n = send_pending()
            if n:
                log.info("emailed %d notifications", n)
        except Exception:  # keep the scheduler alive; the next poll retries
            log.exception("poll failed")
        time.sleep(max(5.0, POLL_SECONDS - (time.monotonic() - started)))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    run_forever()
