"""Check the whole git history and the tracked files for secrets before the repository is made public.

    python scripts/secret_scan.py            (from the repository root)

Looks for every value in backend/.env (and backend/.env.vercel, if present), the database password inside
DATABASE_URL, and common key formats (Anthropic, Resend, GitHub, AWS, Supabase JWTs, private keys, Postgres URLs
with a password). Prints names and counts only, never a value. Exits 1 if anything is found.
"""
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
SKIP = {"ENVIRONMENT", "CORS_ORIGINS", "DAILY_TOKEN_CAP", "DAILY_TTS_CHAR_CAP", "DAILY_STT_SECONDS_CAP",
        "AZURE_SPEECH_REGION", "AGENT_DEV_MODEL"}
PATTERNS = {
    "Anthropic key": r"sk-ant-[A-Za-z0-9_\-]{20,}",
    "Resend key": r"\bre_[A-Za-z0-9]{20,}",
    "GitHub token": r"\bgh[pousr]_[A-Za-z0-9]{30,}",
    "AWS access key": r"\bAKIA[0-9A-Z]{16}\b",
    "JWT (e.g. Supabase key)": r"\beyJhbGciOi[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{20,}\.",
    "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "Postgres URL with password": r"postgres(?:ql)?(?:\+psycopg)?://[^:\s/<>\"']+:(?!<|\[|\*)[^@\s<>\"']+@",
}


def env_values() -> dict[str, str]:
    out: dict[str, str] = {}
    for name in ("backend/.env", "backend/.env.vercel", "backend/.env.github"):
        path = ROOT / name
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                k, v = k.strip(), v.strip().strip("\"'")
                if k not in SKIP and len(v) >= 8:
                    out[f"{k} ({name})"] = v
                if k == "DATABASE_URL" and v:
                    pw = urlsplit(v.replace("+psycopg", "")).password
                    if pw and len(pw) >= 6:
                        out[f"database password ({name})"] = pw
    return out


def main() -> int:
    history = subprocess.run(["git", "log", "-p", "--all", "--full-history", "--no-color"], cwd=ROOT,
                             capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
    files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.split("\n")
    tracked = "".join((ROOT / f).read_text(encoding="utf-8", errors="replace") for f in files
                      if f and (ROOT / f).is_file() and (ROOT / f).stat().st_size < 5_000_000)
    found = 0
    for name, value in env_values().items():
        n = history.count(value) + tracked.count(value)
        found += n
        print(f"{'FOUND' if n else 'ok   '}  {name}: {n}")
    for name, pattern in PATTERNS.items():
        n = len(set(re.findall(pattern, history)) | set(re.findall(pattern, tracked)))
        found += n
        print(f"{'FOUND' if n else 'ok   '}  pattern {name}: {n}")
    print("\nNo secrets found." if not found else "\nSecrets found: do not make the repository public.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
