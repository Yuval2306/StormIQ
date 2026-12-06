"""Copy the StormIQ database to a new, empty Postgres (e.g. a Supabase project in another region).

    cd backend
    uv run python scripts/migrate_db.py            # copy, then verify
    uv run python scripts/migrate_db.py --verify   # only compare source and target

Source: DATABASE_URL from backend/.env (or SOURCE_DATABASE_URL). Read in a READ ONLY transaction, so this
script cannot change it. Target: TARGET_DATABASE_URL, or pasted at a hidden prompt. URLs never go on the
command line, and the script never prints a password.

What it does:
  1. Checks the source schema is at the latest Alembic migration and the target holds no StormIQ data.
  2. Creates the schema on the target with Alembic (the same migrations the app uses).
  3. Checks every table has the same columns and types on both sides.
  4. Copies every table with COPY (binary) in one target transaction, parents before children, in chunks of
     50,000 rows. A dropped source connection is reopened and only that chunk is retried; any other failure
     leaves the target empty, so the script can simply be run again.
  5. Moves the id sequences past the copied ids and turns on row-level security on every table
     (no policies: Supabase's public Data API sees nothing; the app connects as the table owner, which RLS
     does not restrict).
  6. Verifies each table: row count plus a checksum of every row's text, on both sides.

Supabase: give the target's pooler URL. A transaction-pooler URL (port 6543) is switched to the session
pooler (5432, same host) for the copy, which needs a single session.
"""
from __future__ import annotations

import argparse
import getpass
import os
import subprocess
import sys
import time
from pathlib import Path

import psycopg
from sqlalchemy.engine import URL, make_url

BACKEND = Path(__file__).resolve().parents[1]


def _ask(prompt: str) -> str:
    """Hidden prompt in a terminal; a plain line when input is piped."""
    return getpass.getpass(prompt) if sys.stdin.isatty() else sys.stdin.readline()


sys.path.insert(0, str(BACKEND))
os.environ.setdefault("ENVIRONMENT", "worker")  # only the database is needed; no API settings

from app import models  # noqa: F401  (registers the tables)
from app.db import Base

TABLES = [t.name for t in Base.metadata.sorted_tables]  # parents before children


def _url(raw: str) -> URL:
    u = make_url(raw.strip().replace("postgresql+psycopg://", "postgresql://", 1))
    if u.drivername not in ("postgresql", "postgres"):
        sys.exit(f"Not a Postgres URL (scheme {u.drivername!r}).")
    return u


def _safe(u: URL) -> str:
    return f"{u.username}@{u.host}:{u.port}/{u.database}"


def _connect(u: URL, read_only: bool = False) -> psycopg.Connection:
    conn = psycopg.connect(u.render_as_string(hide_password=False), connect_timeout=30)
    conn.autocommit = True  # a SET inside a transaction would be undone by the next rollback
    conn.execute("SET TIME ZONE 0")  # UTC (numeric: needs no tz data); identical timestamp text for the checksums
    conn.execute("SET statement_timeout = 0")  # Supabase's default (2 min) can cut a slow checksum or copy
    conn.execute("SET extra_float_digits = 1")  # exact float text on both sides (Supabase defaults to 0: 15 digits)
    conn.autocommit = False
    conn.read_only = read_only  # every transaction on this connection starts as BEGIN READ ONLY
    if read_only:
        with conn.cursor() as cur:
            cur.execute("SHOW transaction_read_only")
            if cur.fetchone()[0] != "on":
                sys.exit("Could not open the source read-only; stopping.")
        conn.rollback()
    return conn


def _public_tables(cur: psycopg.Cursor) -> set[str]:
    cur.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
    return {r[0] for r in cur.fetchall()}


def _alembic(cur: psycopg.Cursor) -> str | None:
    if "alembic_version" not in _public_tables(cur):
        return None
    cur.execute("SELECT version_num FROM alembic_version")
    row = cur.fetchone()
    return row[0] if row else None


def _head() -> str:
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    return str(ScriptDirectory.from_config(Config(str(BACKEND / "alembic.ini"))).get_current_head())


def _columns(cur: psycopg.Cursor, table: str) -> list[tuple[str, str]]:
    cur.execute("""SELECT a.attname, format_type(a.atttypid, a.atttypmod) FROM pg_attribute a
                   WHERE a.attrelid = %s::regclass AND a.attnum > 0 AND NOT a.attisdropped ORDER BY a.attnum""",
                (f'public."{table}"',))
    return cur.fetchall()


def _fingerprint(cur: psycopg.Cursor, table: str) -> tuple[int, int]:
    """Row count and an order-independent checksum of every row's text form."""
    cur.execute(f'SELECT count(*), coalesce(sum(hashtextextended(t::text, 0)::numeric), 0) FROM public."{table}" t')
    n, h = cur.fetchone()
    return int(n), int(h)


def verify(src: psycopg.Connection, tgt: psycopg.Connection) -> bool:
    ok = True
    print(f"\n{'table':24} {'source rows':>12} {'target rows':>12}  match")
    for t in TABLES + ["alembic_version"]:
        with src.cursor() as a, tgt.cursor() as b:
            fs, ft = _fingerprint(a, t), _fingerprint(b, t)
        same = fs == ft
        ok &= same
        print(f"{t:24} {fs[0]:>12,} {ft[0]:>12,}  {'yes' if same else 'NO (rows differ)'}")
    src.rollback()
    tgt.rollback()
    return ok


def alembic_upgrade(target: URL) -> None:
    env = {**os.environ, "DATABASE_URL": target.render_as_string(hide_password=False), "ENVIRONMENT": "worker",
           "STORMIQ_ENV_FILE": ""}
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, env=env, check=True)


CHUNK_ROWS = 50_000  # one chunk of daily_obs is ~4.5 MB, ~15 s over a slow intercontinental link
RETRIES = 5


def _chunks(src: psycopg.Connection, table: str) -> list[tuple[str, tuple]]:
    """WHERE clauses (keyset ranges on the primary key) that split a table into chunks of CHUNK_ROWS rows."""
    pk = [c.name for c in Base.metadata.tables[table].primary_key.columns]
    key = ", ".join(f'"{c}"' for c in pk)
    with src.cursor() as a:
        a.execute(f'SELECT {key} FROM (SELECT {key}, row_number() OVER (ORDER BY {key}) AS rn '
                  f'FROM public."{table}") x WHERE rn % {CHUNK_ROWS} = 1 ORDER BY rn')
        starts = [tuple(r) for r in a.fetchall()]
    src.rollback()
    if not starts:
        return []
    ph = ", ".join(["%s"] * len(pk))
    out = []
    for i, lo in enumerate(starts):
        if i + 1 < len(starts):
            out.append((f"({key}) >= ({ph}) AND ({key}) < ({ph})", lo + starts[i + 1]))
        else:
            out.append((f"({key}) >= ({ph})", lo))
    return out


def copy(src_url: URL, src: psycopg.Connection, tgt: psycopg.Connection) -> psycopg.Connection:
    """Copy every table in one target transaction. Each chunk is a savepoint: if the source connection drops,
    the chunk is undone, the source is reopened (read-only) and the chunk is copied again. Returns the source
    connection in use at the end."""
    started = time.monotonic()
    with tgt.transaction():
        for t in TABLES:
            cols = ", ".join(f'"{c}"' for c, _ in _columns(src.cursor(), t))
            src.rollback()
            chunks, size = _chunks(src, t), 0
            for where, params in chunks:
                for attempt in range(1, RETRIES + 1):
                    try:
                        with tgt.transaction(), src.cursor() as a, tgt.cursor() as b:
                            with a.copy(f'COPY (SELECT {cols} FROM public."{t}" WHERE {where}) TO STDOUT (FORMAT BINARY)',
                                        params) as out, \
                                 b.copy(f'COPY public."{t}" ({cols}) FROM STDIN (FORMAT BINARY)') as inp:
                                for data in out:
                                    inp.write(data)
                                    size += len(data)
                        src.rollback()
                        break
                    except psycopg.OperationalError as e:
                        if not src.broken or attempt == RETRIES:
                            raise
                        print(f"    source connection dropped ({str(e)[:60]}); retry {attempt}/{RETRIES - 1}")
                        time.sleep(3 * attempt)
                        src = _connect(src_url, read_only=True)
            print(f"  copied {t:24} {size / 1e6:8.1f} MB  ({len(chunks)} chunk{'s' * (len(chunks) != 1)})")
        with tgt.cursor() as b:
            for t in TABLES:  # id sequences continue after the copied ids
                for col, _ in _columns(b, t):
                    b.execute("SELECT pg_get_serial_sequence(%s, %s)", (f'public."{t}"', col))
                    seq = b.fetchone()[0]
                    if seq:
                        b.execute(f'SELECT setval(%s, coalesce((SELECT max("{col}") FROM public."{t}"), 0) + 1, false)',
                                  (seq,))
            for t in TABLES + ["alembic_version"]:
                b.execute(f'ALTER TABLE public."{t}" ENABLE ROW LEVEL SECURITY')
    tgt.autocommit = True
    tgt.execute("ANALYZE")
    tgt.autocommit = False
    print(f"  done in {time.monotonic() - started:.0f} s")
    return src


def main() -> int:
    p = argparse.ArgumentParser(description="Copy the StormIQ database to a new Postgres.")
    p.add_argument("--verify", action="store_true", help="only compare source and target")
    args = p.parse_args()

    raw_src = os.environ.get("SOURCE_DATABASE_URL")
    if not raw_src:
        os.environ.setdefault("ENVIRONMENT", "worker")
        from app.config import get_settings
        raw_src = get_settings().database_url
    if not raw_src:
        sys.exit("No source: set DATABASE_URL in backend/.env or SOURCE_DATABASE_URL.")
    raw_tgt = os.environ.get("TARGET_DATABASE_URL") or _ask("New database URL (hidden): ")
    src, tgt = _url(raw_src), _url(raw_tgt)
    if tgt.port == 6543:
        tgt = tgt.set(port=5432)
        print("Using the target's session pooler (port 5432) for the copy.")
    if (src.host, src.port, src.database, src.username) == (tgt.host, tgt.port, tgt.database, tgt.username):
        sys.exit("Source and target are the same database.")
    print(f"source: {_safe(src)}  (read-only)\ntarget: {_safe(tgt)}")

    s, t = _connect(src, read_only=True), _connect(tgt)
    if args.verify:
        ok = verify(s, t)
        print("\nAll tables match." if ok else "\nMISMATCH: some tables differ.")
        return 0 if ok else 1

    head = _head()
    with s.cursor() as a:
        at = _alembic(a)
        extra = _public_tables(a) - set(TABLES) - {"alembic_version"}
    s.rollback()
    if at != head:
        sys.exit(f"Source schema is at {at}, not the latest migration {head}. Run `alembic upgrade head` on it first.")
    if extra:
        sys.exit(f"Source has tables this script does not know: {sorted(extra)}")

    with t.cursor() as b:
        existing = _public_tables(b) & set(TABLES)
        filled = [x for x in sorted(existing) if _fingerprint(b, x)[0]]
    t.rollback()
    if filled:
        sys.exit(f"Target already has data in {filled}. Use a new, empty database (or run --verify).")

    print("\n1/3 schema (alembic upgrade head on the target)")
    t.close()
    alembic_upgrade(tgt)
    t = _connect(tgt)
    with s.cursor() as a, t.cursor() as b:
        diff = [x for x in TABLES if _columns(a, x) != _columns(b, x)]
    s.rollback()
    t.rollback()
    if diff:
        sys.exit(f"Column definitions differ for {diff}; nothing was copied.")

    print("\n2/3 data")
    s = copy(src, s, t)

    print("\n3/3 verify")
    ok = verify(s, t)
    print("\nAll tables match." if ok else "\nMISMATCH: do not switch DATABASE_URL. Re-create the target and run again.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
