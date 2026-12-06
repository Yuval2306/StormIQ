"""Alert notifications: email via Resend (decision D-22). In-app delivery reads
the notifications table. Emails are sent once per notification (emailed_at)."""
from __future__ import annotations

import logging
from datetime import UTC, datetime

import httpx
from sqlalchemy import select

from app.config import get_settings
from app.db import session_scope
from app.models import Notification
from app.services.strategic import hubs

log = logging.getLogger("stormiq.notify")
LEVEL_EN = {"normal": "Normal", "elevated": "Elevated", "high": "High", "critical": "Critical"}
LEVEL_HE = {"normal": "רגיל", "elevated": "מוגבר", "high": "גבוה", "critical": "קריטי"}


BAND_EN = {"very_low": "Very low", "low": "Low", "moderate": "Moderate", "high": "High", "very_high": "Very high"}
BAND_HE = {"very_low": "נמוך מאוד", "low": "נמוך", "moderate": "בינוני", "high": "גבוה", "very_high": "גבוה מאוד"}
HAZARD_EN = {"COMPOSITE": "Overall", "HUR": "Hurricane", "FLD": "Flood", "WIN": "Winter weather",
             "HEAT": "Extreme heat", "COLD": "Extreme cold"}


def render(n: Notification) -> tuple[str, str]:
    h = hubs()[n.hub_id]
    arrow = "▲" if n.direction == "up" else "▼"
    if n.kind == "strategic_band":
        hz = HAZARD_EN.get(n.detail.get("hazard", ""), n.detail.get("hazard", ""))
        subject = f"[StormIQ] {arrow} {h.name_en} ({h.id}) long-term {hz} risk {BAND_EN.get(n.to_level, n.to_level)}"
        text = (f"{h.name_en} ({h.id}): long-term {hz} exposure moved from {BAND_EN.get(n.from_level or '', '-')} "
                f"to {BAND_EN.get(n.to_level, n.to_level)} (score {n.detail.get('score')}) after the data refresh of "
                f"{n.detail.get('data_as_of')}.\n\n"
                f"{h.name_he}: רמת החשיפה ארוכת הטווח השתנתה מ{BAND_HE.get(n.from_level or '', '-')} "
                f"ל{BAND_HE.get(n.to_level, n.to_level)}.\n")
        return subject, text
    subject = f"[StormIQ] {arrow} {h.name_en} ({h.id}) operational risk {LEVEL_EN[n.to_level]}"
    text = (
        f"{h.name_en} ({h.id}): operational risk changed from {LEVEL_EN.get(n.from_level or '', '-')} "
        f"to {LEVEL_EN[n.to_level]} (score {n.detail.get('score')}).\n"
        f"Triggering NWS alerts: {', '.join(n.alert_ids) or 'none (all clear)'}\n\n"
        f"{h.name_he}: רמת הסיכון התפעולי השתנתה מ{LEVEL_HE.get(n.from_level or '', '-')} ל{LEVEL_HE[n.to_level]}.\n"
    )
    return subject, text


def send_pending(client: httpx.Client | None = None) -> int:
    s_cfg = get_settings()
    if not (s_cfg.resend_api_key and s_cfg.alert_email_from and s_cfg.alert_email_to):
        return 0
    sent = 0
    own = client is None
    client = client or httpx.Client(timeout=20)
    try:
        with session_scope() as s:
            pending = list(s.scalars(select(Notification).where(Notification.emailed_at.is_(None))
                                     .order_by(Notification.created_at).limit(20)))
            for n in pending:
                subject, text = render(n)
                r = client.post("https://api.resend.com/emails",
                                headers={"Authorization": f"Bearer {s_cfg.resend_api_key.get_secret_value()}"},
                                json={"from": s_cfg.alert_email_from, "to": s_cfg.alert_email_to,
                                      "subject": subject, "text": text})
                if r.status_code < 300:
                    n.emailed_at = datetime.now(UTC)
                    sent += 1
                else:
                    log.warning("email failed for notification %s: %s", n.id, r.status_code)
                    break
    finally:
        if own:
            client.close()
    return sent
