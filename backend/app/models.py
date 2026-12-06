"""ORM models. Schema changes go through Alembic migrations (backend/migrations)."""
from __future__ import annotations

import uuid
from datetime import UTC, date, datetime

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, JSONType


def utcnow() -> datetime:
    return datetime.now(UTC)


class Hub(Base):
    __tablename__ = "hubs"
    id: Mapped[str] = mapped_column(String(8), primary_key=True)
    name_en: Mapped[str] = mapped_column(String(80))
    name_he: Mapped[str] = mapped_column(String(80))
    state: Mapped[str] = mapped_column(String(2))
    region: Mapped[str] = mapped_column(String(32))
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    is_port: Mapped[bool] = mapped_column(Boolean, default=False)
    county_fips: Mapped[str] = mapped_column(String(5))
    county: Mapped[str] = mapped_column(String(80))
    nws_zone: Mapped[str | None] = mapped_column(String(8))     # forecast zone UGC, e.g. TXZ213
    nws_county: Mapped[str | None] = mapped_column(String(8))   # county UGC, e.g. TXC201
    nws_office: Mapped[str | None] = mapped_column(String(4))
    notes_en: Mapped[str] = mapped_column(Text, default="")


class StrategicInput(Base):
    """One indicator value per hub per data vintage (the scoring engine's input)."""
    __tablename__ = "strategic_inputs"
    hub_id: Mapped[str] = mapped_column(ForeignKey("hubs.id"), primary_key=True)
    indicator: Mapped[str] = mapped_column(String(40), primary_key=True)
    data_as_of: Mapped[date] = mapped_column(Date, primary_key=True)
    value: Mapped[float | None] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(16))


class StrategicRun(Base):
    """A scored snapshot (default weights) — used to detect strategic band changes."""
    __tablename__ = "strategic_runs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    methodology_version: Mapped[str] = mapped_column(String(16))
    data_as_of: Mapped[date] = mapped_column(Date)
    bands: Mapped[dict] = mapped_column(JSONType)               # {hub: {hazard|"composite": band}}


class NwsAlert(Base):
    __tablename__ = "nws_alerts"
    id: Mapped[str] = mapped_column(String(200), primary_key=True)   # NWS alert URN
    event: Mapped[str] = mapped_column(String(80))
    severity: Mapped[str | None] = mapped_column(String(16))
    certainty: Mapped[str | None] = mapped_column(String(16))
    urgency: Mapped[str | None] = mapped_column(String(16))
    sent: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    onset: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ends: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    headline: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    instruction: Mapped[str | None] = mapped_column(Text)
    area_desc: Mapped[str | None] = mapped_column(Text)
    zones: Mapped[list] = mapped_column(JSONType)               # UGC codes
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class HubAlert(Base):
    __tablename__ = "hub_alerts"
    hub_id: Mapped[str] = mapped_column(ForeignKey("hubs.id"), primary_key=True)
    alert_id: Mapped[str] = mapped_column(ForeignKey("nws_alerts.id"), primary_key=True)
    points: Mapped[float] = mapped_column(Float)
    matched_on: Mapped[str] = mapped_column(String(8), default="zone")   # zone | county (county-wide alert)


class OperationalStatus(Base):
    """Current operational level per hub (one row per hub, updated each poll)."""
    __tablename__ = "operational_status"
    hub_id: Mapped[str] = mapped_column(ForeignKey("hubs.id"), primary_key=True)
    level: Mapped[str] = mapped_column(String(16))
    score: Mapped[float] = mapped_column(Float)
    below_count: Mapped[int] = mapped_column(Integer, default=0)   # consecutive polls below the down threshold
    alert_ids: Mapped[list] = mapped_column(JSONType, default=list)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class OperationalHistory(Base):
    __tablename__ = "operational_history"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    hub_id: Mapped[str] = mapped_column(ForeignKey("hubs.id"), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    level: Mapped[str] = mapped_column(String(16))
    score: Mapped[float] = mapped_column(Float)


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    hub_id: Mapped[str] = mapped_column(ForeignKey("hubs.id"))
    kind: Mapped[str] = mapped_column(String(24))               # operational_level | strategic_band
    from_level: Mapped[str | None] = mapped_column(String(16))
    to_level: Mapped[str] = mapped_column(String(16))
    direction: Mapped[str] = mapped_column(String(8))           # up | down
    alert_ids: Mapped[list] = mapped_column(JSONType, default=list)
    detail: Mapped[dict] = mapped_column(JSONType, default=dict)
    emailed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Conversation(Base):
    __tablename__ = "conversations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    title: Mapped[str | None] = mapped_column(String(200))


class Message(Base):
    """Append-only, verbatim API content (needed for preserved thinking)."""
    __tablename__ = "messages"
    __table_args__ = (UniqueConstraint("conversation_id", "seq"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    role: Mapped[str] = mapped_column(String(16))              # user | assistant | system
    content: Mapped[list | str] = mapped_column(JSONType)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    meta: Mapped[dict] = mapped_column(JSONType, default=dict)  # usage, grounding result, ui language


class UsageDaily(Base):
    __tablename__ = "usage_daily"
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    tts_chars: Mapped[int] = mapped_column(Integer, default=0)
    stt_seconds: Mapped[float] = mapped_column(Float, default=0.0)


class DailyObs(Base):
    """NOAA GHCN-Daily observations for the hubs' weather stations (decision D-46). Informational only:
    feeds no score. Values in imperial units; None = missing or failed NOAA quality control."""
    __tablename__ = "daily_obs"
    station_id: Mapped[str] = mapped_column(String(16), primary_key=True)
    obs_date: Mapped[date] = mapped_column("date", Date, primary_key=True)
    tmax_f: Mapped[float | None] = mapped_column(Float)
    tmin_f: Mapped[float | None] = mapped_column(Float)
    prcp_in: Mapped[float | None] = mapped_column(Float)
    snow_in: Mapped[float | None] = mapped_column(Float)
    snwd_in: Mapped[float | None] = mapped_column(Float)
    prcp_trace: Mapped[bool] = mapped_column(Boolean, default=False)
    snow_trace: Mapped[bool] = mapped_column(Boolean, default=False)
