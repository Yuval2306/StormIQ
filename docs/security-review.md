# Security review (2026-12-06, before the first public deploy)

Scope: the repository and its history, dependencies, the API's access controls, configuration, and the planned
hosting (Vercel + Supabase + cron-job.org + GitHub Actions). Production was only read, in READ ONLY transactions.

## Checks run

| Check | Result |
|---|---|
| Secrets in the git history (all commits, every branch) and in tracked files: every value in `backend/.env` and the database password, plus key formats (Anthropic, Resend, GitHub, AWS, JWT, private keys, Postgres URLs with a password). Re-run with `python scripts/secret_scan.py` | None found |
| Personal data in tracked files (the owner's email address) | None. The address appears only in git commit author lines |
| `.gitignore` covers `.env`, `.env.*` (except `.env.example`), raw session exports, `.vercel/`, local databases, `.claude/settings.local.json` | Yes |
| Python dependencies (`pip-audit` on the locked production set) | No known vulnerabilities |
| JavaScript dependencies (`pnpm audit --prod`) | No known vulnerabilities |
| Backend tests (260), lint; frontend lint, types, production build | Pass |
| Agent eval suite against a copy of the production data (31 turns, real model) | 31/31 pass |

## Controls in place

- **Access gate (D-21):** one shared password; login sets an httpOnly cookie, `Secure` in production, `SameSite=Lax`,
  containing only an HMAC-SHA256-signed expiry (12 h). Password and signature are compared in constant time. All
  `/api` routes except login, session and health require it.
- **Fails closed (D-31):** in production the API will not start without `APP_PASSWORD`, `DATABASE_URL` and a
  non-default `SESSION_SECRET`. The new `worker` mode (daily job) needs only the database, and the API refuses to
  start in that mode, so the relaxed check cannot expose an open API.
- **Cron endpoint:** `/api/internal/poll` needs `Authorization: Bearer <CRON_SECRET>` (constant-time comparison), returns
  404 while the secret is unset, and only triggers the same poll the scheduler runs anyway. It takes no input.
- **Keys stay server-side:** Anthropic, Azure Speech and Resend are called only from the API; the browser talks to
  one origin (the frontend), which proxies `/api/*`.
- **Spend limits:** daily caps on model tokens, text-to-speech characters and speech-to-text seconds. Chat messages are
  limited to 4,000 characters, recordings to 60 s, TTS text to 20,000 characters.
- **Model output is not trusted for numbers:** scores are computed in code; a grounding check verifies every figure
  in an answer against tool results (D-15, D-47).
- **Input validation:** strict Pydantic models (unknown fields rejected), SQLAlchemy ORM only (no string-built SQL in
  the API), no user-supplied URLs fetched (no SSRF surface).

## Fixed in this review

| Finding | Fix |
|---|---|
| Supabase's public Data API can read and write every table when row-level security is off. It is off in the current (Singapore) project | The migration enables RLS on every table in the new project, with no policies, so the Data API sees nothing. The app connects as the table owner, which RLS does not restrict. The Singapore project is left untouched as agreed; it is to be paused after the move |
| FastAPI served its interactive docs and full schema (`/docs`, `/openapi.json`) publicly | Turned off in production |
| No browser hardening headers | The frontend now sends `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `X-Frame-Options: SAMEORIGIN`, a `Permissions-Policy` (camera and location off, microphone for this site only), and no `X-Powered-By` |
| The database read in the migration relied on a startup option the Supabase pooler ignores | The migration script opens every source transaction as READ ONLY and checks it before reading |

## Known limitations (accepted for v1)

1. **Login rate limit behind Vercel.** It allows 5 failed attempts per 5 minutes per client IP, held in memory.
   On Vercel each function instance keeps its own count. Vercel also overwrites `X-Forwarded-For`, so for logins
   through the frontend the API may see a Vercel address rather than the visitor's. Then all visitors share one
   bucket: 5 wrong passwords by anyone lock everyone out for 5 minutes. That fails safe, but could annoy during a demo.
   A durable fix (a signed client-IP header from the frontend, or counting in the database) is a follow-up.
2. **Shared password, no per-user accounts** (assumption A-5). Anyone with the password sees all conversations.
3. **No Content-Security-Policy.** The map loads tiles, radar frames and a worker from several origins, so a CSP
   needs its own testing pass.
4. **The old Singapore project has RLS off.** It is paused right after the new deployment passes its smoke test
   (launch checklist step 10), and its keys were never published.
5. **Session cookies cannot be revoked one by one.** Rotating `SESSION_SECRET` signs everyone out.
