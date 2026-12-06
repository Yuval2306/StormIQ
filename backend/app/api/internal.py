"""Endpoints for the scheduler, not for people (decision D-57).

Serverless hosting has no always-on process, so an external cron service (cron-job.org) calls
POST /api/internal/poll every 10 minutes. It runs one NWS poll and emails any new notifications,
the same work as one turn of app.worker's loop. It is not behind the login cookie: it needs
"Authorization: Bearer <CRON_SECRET>" and is switched off while CRON_SECRET is unset.
"""
from __future__ import annotations

import hmac

from fastapi import APIRouter, Depends, Header, HTTPException, status

from app.config import get_settings
from app.worker import poll_and_notify

router = APIRouter(prefix="/api/internal", tags=["internal"])


def require_cron(authorization: str | None = Header(default=None)) -> None:
    secret = get_settings().cron_secret
    if secret is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not Found")
    expected = f"Bearer {secret.get_secret_value()}".encode()
    if not authorization or not hmac.compare_digest(authorization.encode(), expected):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Unauthorized")


# GET as well as POST: Vercel Cron and some cron services can only send GET.
@router.api_route("/poll", methods=["GET", "POST"], dependencies=[Depends(require_cron)])
def poll() -> dict:
    return poll_and_notify()
