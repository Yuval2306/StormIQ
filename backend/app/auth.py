"""Shared-password access gate (decision D-21).

POST /api/auth/login with the password sets a signed, httpOnly session cookie.
Every /api route except login and health requires that cookie. The cookie
holds only an expiry timestamp signed with HMAC-SHA256 — no user data.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import time
from collections import defaultdict, deque

from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import BaseModel

from .config import get_settings

COOKIE = "stormiq_session"
router = APIRouter(prefix="/api/auth", tags=["auth"])
_attempts: dict[str, deque[float]] = defaultdict(deque)
MAX_ATTEMPTS, WINDOW_S = 5, 300


def _sign(payload: bytes) -> str:
    key = get_settings().session_secret.get_secret_value().encode()
    sig = hmac.new(key, payload, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(payload).decode() + "." + base64.urlsafe_b64encode(sig).decode()


def make_token(now: float | None = None) -> str:
    exp = int((now or time.time()) + get_settings().session_ttl_hours * 3600)
    return _sign(str(exp).encode())


def verify_token(token: str | None, now: float | None = None) -> bool:
    if not token or "." not in token:
        return False
    try:
        payload = base64.urlsafe_b64decode(token.split(".", 1)[0])
    except ValueError:
        return False
    if not hmac.compare_digest(_sign(payload), token):
        return False
    return int(payload) > (now or time.time())


def gate_enabled() -> bool:
    return get_settings().app_password is not None


def require_session(request: Request) -> None:
    """FastAPI dependency for protected routes."""
    if gate_enabled() and not verify_token(request.cookies.get(COOKIE)):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Login required")


class LoginBody(BaseModel):
    password: str


@router.post("/login", status_code=204)
def login(body: LoginBody, request: Request, response: Response) -> None:
    s = get_settings()
    # Behind the Vercel proxy every request comes from Vercel; the first X-Forwarded-For hop is the browser.
    fwd = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    ip = fwd or (request.client.host if request.client else "unknown")
    q, now = _attempts[ip], time.time()
    while q and now - q[0] > WINDOW_S:
        q.popleft()
    if len(q) >= MAX_ATTEMPTS:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many attempts; try again in a few minutes")
    if s.app_password is None:
        return
    if not hmac.compare_digest(body.password.encode(), s.app_password.get_secret_value().encode()):
        q.append(now)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong password")
    response.set_cookie(COOKIE, make_token(), max_age=s.session_ttl_hours * 3600, httponly=True,
                        secure=s.is_production, samesite="lax", path="/")


@router.post("/logout", status_code=204)
def logout(response: Response) -> None:
    response.delete_cookie(COOKIE, path="/")


@router.get("/session")
def session(request: Request) -> dict:
    return {"gate_enabled": gate_enabled(),
            "authenticated": (not gate_enabled()) or verify_token(request.cookies.get(COOKIE))}
