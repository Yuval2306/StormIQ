"""Database engine/session. Postgres (Supabase) in production; SQLite file for
local dev and tests when DATABASE_URL is unset."""
from __future__ import annotations

from collections.abc import Generator, Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import JSON, create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import BACKEND_DIR, get_settings

JSONType = JSON().with_variant(JSONB(), "postgresql")


class Base(DeclarativeBase):
    pass


def database_url() -> str:
    url = get_settings().database_url
    if url:
        # Supabase gives postgresql://...; use the psycopg 3 driver
        return url.replace("postgresql://", "postgresql+psycopg://", 1) if url.startswith("postgresql://") else url
    return f"sqlite:///{BACKEND_DIR / 'stormiq-dev.db'}"


TRANSACTION_POOLER_PORT = 6543  # Supabase's transaction-mode pooler (Supavisor), meant for serverless


def engine_kwargs(url: str) -> dict:
    """Connection settings per database. SQLite: one file shared across threads. Supabase transaction pooler
    (serverless hosting): a server connection is lent per transaction, so psycopg must not prepare statements,
    and each function instance keeps only a few short-lived client connections."""
    kwargs: dict = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    elif make_url(url).port == TRANSACTION_POOLER_PORT:
        kwargs |= {"connect_args": {"prepare_threshold": None}, "pool_size": 2, "max_overflow": 3, "pool_recycle": 300}
    return kwargs


@lru_cache
def get_engine() -> Engine:
    url = database_url()
    return create_engine(url, **engine_kwargs(url))


@lru_cache
def _sessionmaker() -> sessionmaker[Session]:
    return sessionmaker(get_engine(), expire_on_commit=False)


@contextmanager
def session_scope() -> Generator[Session]:
    s = _sessionmaker()()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


def get_session() -> Iterator[Session]:
    """FastAPI dependency."""
    with session_scope() as s:
        yield s
