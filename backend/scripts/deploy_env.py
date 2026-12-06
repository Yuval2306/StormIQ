"""Write the production environment files from backend/.env, ready to paste or upload.

    cd backend
    uv run python scripts/deploy_env.py --frontend-url https://stormiq-app.vercel.app

Asks (hidden) for the production database URL; press Enter to keep DATABASE_URL from backend/.env.
A Supabase pooler URL is switched to the transaction pooler (port 6543), which suits serverless.

Writes, both ignored by git (.env.*):
  backend/.env.vercel  every variable the backend's Vercel project needs, with ENVIRONMENT=production and a
                       new CRON_SECRET (reused if the file already has one). Paste its content into
                       Vercel > backend project > Settings > Environment Variables (paste accepts a whole .env).
  backend/.env.github  the four secrets of the daily GitHub job:  gh secret set -f backend/.env.github

Prints variable names only, never values.
"""
from __future__ import annotations

import argparse
import getpass
import secrets
import sys
from pathlib import Path

from sqlalchemy.engine import make_url

BACKEND = Path(__file__).resolve().parents[1]


def _ask(prompt: str) -> str:
    """Hidden prompt in a terminal; a plain line when input is piped."""
    return getpass.getpass(prompt) if sys.stdin.isatty() else sys.stdin.readline()


API_KEYS = ["APP_PASSWORD", "SESSION_SECRET", "DATABASE_URL", "ANTHROPIC_API_KEY", "DAILY_TOKEN_CAP",
            "AZURE_SPEECH_KEY", "AZURE_SPEECH_REGION", "DAILY_TTS_CHAR_CAP", "DAILY_STT_SECONDS_CAP",
            "RESEND_API_KEY", "ALERT_EMAIL_FROM", "ALERT_EMAIL_TO"]
JOB_KEYS = ["DATABASE_URL", "RESEND_API_KEY", "ALERT_EMAIL_FROM", "ALERT_EMAIL_TO"]
REQUIRED = ["APP_PASSWORD", "SESSION_SECRET", "DATABASE_URL"]


def read_env(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not path.exists():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            v = v.strip()
            if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
                v = v[1:-1]
            if v:
                out[k.strip()] = v
    return out


def transaction_pooler(url: str) -> str:
    u = make_url(url)
    if (u.host or "").endswith(".pooler.supabase.com") and u.port == 5432:
        u = u.set(port=6543)
        print("DATABASE_URL: switched to the Supabase transaction pooler (port 6543).")
    return u.render_as_string(hide_password=False)


def write(path: Path, values: dict[str, str]) -> None:
    def fmt(v: str) -> str:  # quote values with spaces or '#', so dotenv parsers keep them whole
        return f'"{v}"' if any(c in v for c in " #") and '"' not in v else v
    path.write_text("".join(f"{k}={fmt(v)}\n" for k, v in values.items()), encoding="utf-8")
    print(f"wrote {path.relative_to(BACKEND.parent)}: {', '.join(values)}")


def main() -> int:
    p = argparse.ArgumentParser(description="Write the production environment files from backend/.env.")
    p.add_argument("--frontend-url", help="the frontend's address, e.g. https://stormiq-app.vercel.app (for CORS)")
    args = p.parse_args()

    env = read_env(BACKEND / ".env")
    new_db = _ask("Production DATABASE_URL (hidden; Enter = keep the one in backend/.env): ").strip()
    if new_db:
        env["DATABASE_URL"] = new_db
    missing = [k for k in REQUIRED if not env.get(k)]
    if missing:
        sys.exit(f"backend/.env is missing {missing}.")
    env["DATABASE_URL"] = transaction_pooler(env["DATABASE_URL"])

    api = {"ENVIRONMENT": "production"} | {k: env[k] for k in API_KEYS if env.get(k)}
    if args.frontend_url:
        api["CORS_ORIGINS"] = f'["{args.frontend_url.rstrip("/")}"]'
    api["CRON_SECRET"] = read_env(BACKEND / ".env.vercel").get("CRON_SECRET") or secrets.token_urlsafe(32)
    write(BACKEND / ".env.vercel", api)
    write(BACKEND / ".env.github", {k: env[k] for k in JOB_KEYS if env.get(k)})
    skipped = [k for k in API_KEYS if not env.get(k)]
    if skipped:
        print(f"not set in backend/.env, left out: {', '.join(skipped)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
