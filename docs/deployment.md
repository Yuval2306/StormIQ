# Deployment

Free tiers only: two Vercel Hobby projects, a Supabase free project, cron-job.org and GitHub Actions
(decision D-57). For the first launch, follow [launch-checklist.md](launch-checklist.md); this page is the reference.

## Topology

| What | Where | Config in the repo |
|---|---|---|
| Frontend (Next.js) | Vercel project, Root Directory `frontend` | `frontend/next.config.ts`; `/api/*` is rewritten to `BACKEND_URL`, and `/api/chat` streams through `src/app/api/chat/route.ts` (300 s) |
| API (FastAPI) | Vercel project, Root Directory `backend`, region `iad1` (Washington DC) | `backend/pyproject.toml` (`[tool.vercel] entrypoint = "app.main:app"`, dependencies, `uv.lock`), `backend/.python-version` (3.12), `backend/vercel.json` (region) |
| Database | Supabase project in East US (North Virginia), Postgres 17 | `backend/migrations/` (Alembic) |
| NWS poll, every 10 min | cron-job.org → `POST https://<api>/api/internal/poll` with `Authorization: Bearer <CRON_SECRET>` | `backend/app/api/internal.py`, `backend/app/worker.py` |
| Daily job | GitHub Actions, 06:17 and 18:17 UTC | `.github/workflows/daily-jobs.yml` (`python -m app.worker --daily`) |
| CI | GitHub Actions on push and pull request | `.github/workflows/ci.yml` |

Why this shape: Vercel has no always-on process on the free plan and its own cron runs at most daily on Hobby, so the
10-minute poll is an HTTP call from cron-job.org (free, every minute allowed, 30 s timeout). The daily weather
refresh can take a few minutes, so it runs on GitHub Actions instead of inside a request. The API sits next to the
database, because an agent turn makes several database round trips (D-43).

## Environment variables

### Backend (Vercel project for `backend/`)

`backend/scripts/deploy_env.py` writes all of these to `backend/.env.vercel` (git-ignored) from your local
`backend/.env`. Paste that file's content into Vercel > project > Settings > Environment Variables; the form accepts a
whole `.env` at once.

| Variable | Value |
|---|---|
| `ENVIRONMENT` | `production` (the API refuses to start without the next three) |
| `APP_PASSWORD`, `SESSION_SECRET` | the shared password, and a long random string that signs the cookie |
| `DATABASE_URL` | Supabase **Transaction pooler** URL, port **6543**. The app then turns off prepared statements and keeps a small pool |
| `CRON_SECRET` | long random string; the same value goes into the cron-job.org request header |
| `ANTHROPIC_API_KEY`, `DAILY_TOKEN_CAP` | agent; daily token cap |
| `AZURE_SPEECH_KEY`, `AZURE_SPEECH_REGION`, `DAILY_TTS_CHAR_CAP`, `DAILY_STT_SECONDS_CAP` | voice |
| `RESEND_API_KEY`, `ALERT_EMAIL_FROM`, `ALERT_EMAIL_TO` | alert emails |
| `CORS_ORIGINS` | optional. The browser reaches the API through the frontend's own domain, so CORS is not used in production |

Environment variables are read when a deployment starts: after changing one, redeploy (Deployments > ⋯ > Redeploy).

### Frontend (Vercel project for `frontend/`)

| Variable | Value |
|---|---|
| `BACKEND_URL` | the API's production address, e.g. `https://stormiq-api.vercel.app` (no trailing slash). It is built into the rewrites at build time, so redeploy the frontend after changing it |

### GitHub Actions (daily job)

Secrets `DATABASE_URL`, `RESEND_API_KEY`, `ALERT_EMAIL_FROM`, `ALERT_EMAIL_TO` (written to `backend/.env.github` by
the same script; upload with `gh secret set -f backend/.env.github`), and the repository **variable**
`JOBS_ENABLED=true`. Without that variable the schedule does nothing; "Run workflow" works either way. The job runs
with `ENVIRONMENT=worker`, which needs only `DATABASE_URL` and can never serve the API.

## Database

- **Moving to a new database:** `cd backend; uv run python scripts/migrate_db.py`, then paste the new URL at the
  hidden prompt. It reads the old database in READ ONLY transactions, builds the schema on the new one with
  Alembic, copies every table with binary COPY in 50,000-row chunks (a dropped connection retries only that chunk;
  any other failure leaves the target empty), moves the id sequences on, turns row-level security on, and verifies
  every table by row count and checksum. `--verify` repeats only the comparison. Rehearsed on 2026-12-06 from the
  Singapore project into a local Postgres: 13 tables, 585,384 weather rows, all matching, in about 4 minutes.
- **Schema changes:** `cd backend; uv run alembic revision --autogenerate -m "..."`, then
  `uv run alembic upgrade head` with `DATABASE_URL` pointing at production. The app does not migrate on start.
- The free project pauses after 7 days without activity; the 10-minute poll should count as activity. If it is ever
  paused, restore it from the Supabase dashboard.

## Scheduled work

| Job | Trigger | What it does | Failure shows up as |
|---|---|---|---|
| Poll | cron-job.org, every 10 min | NWS alerts for every hub → levels → notifications → emails | cron-job.org marks the run failed (and emails you, if enabled). After 30 min without a successful poll the app shows the stale-data banner (D-54) |
| Daily | GitHub Actions, 06:17 and 18:17 UTC | last 45 days of NOAA observations; long-term band check → notifications → emails | a red run in the Actions tab (GitHub emails the repository owner) |

A cron-job.org timeout (30 s) does not necessarily mean the poll failed: the function keeps running and finishes the
poll. A poll normally takes a few seconds.

Locally, `uv run python -m app.worker` runs both jobs in a loop; `--poll` and `--daily` run one of them once.

## Rollback

- **App:** Vercel > project > Deployments > pick the previous one > ⋯ > Promote to Production.
- **Database:** set `DATABASE_URL` back to the old project's URL (Vercel backend project, and the GitHub secret),
  then redeploy the backend. The old Supabase project is left untouched by the migration; keep it for a week.

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| Backend deploy fails: no entrypoint found | Vercel did not pick up `[tool.vercel]`. Add `backend/index.py` containing `from app.main import app` and redeploy |
| Backend logs `Production config incomplete` | `APP_PASSWORD`, `DATABASE_URL` or `SESSION_SECRET` missing in the backend project's variables |
| Every API call returns 404 from the frontend | `BACKEND_URL` missing or wrong; fix it and redeploy the frontend |
| API calls return a Vercel login page (401) | Deployment Protection covers the API's address: use its production domain, or turn protection off for that project |
| `prepared statement "_pg3_0" already exists` | `DATABASE_URL` uses port 6543 but not through the app's engine (e.g. a one-off script). The app handles it automatically |
| Poll returns 404 | `CRON_SECRET` is not set in the backend project (the endpoint is off without it) |
| Poll returns 401 | the header must be exactly `Authorization: Bearer <CRON_SECRET>` |
