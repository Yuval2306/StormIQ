# StormIQ: architecture as built

This describes the system as it runs, as of 2026-12-07. [architecture-proposal.md](architecture-proposal.md) is the
planning-phase proposal and is kept for history; where they differ, this file and [decisions.md](decisions.md) win.

## The pieces

```mermaid
flowchart LR
  user([Analyst's browser])
  subgraph vercel_fe [Vercel project: frontend, iad1]
    next[Next.js 16 app<br/>map, chat, tour]
    chatroute[/api/chat route handler<br/>SSE pipe, 300 s/]
  end
  subgraph vercel_be [Vercel project: backend, iad1]
    api[FastAPI function<br/>app.main:app]
  end
  db[(Supabase Postgres<br/>us-east-1)]
  cron[cron-job.org<br/>every 10 min]
  gha[GitHub Actions<br/>daily, 06:17 + 18:17 UTC]
  anthropic[Anthropic API<br/>claude-opus-5-5]
  azure[Azure AI Speech]
  resend[Resend email]
  nws[NWS alerts API]
  ncei[NOAA NCEI daily obs]
  iem[IEM VTEC archive<br/>and NEXRAD tiles]

  user -->|pages, /api/* rewrites| next
  user -->|chat| chatroute
  next -->|rewrite /api/*| api
  chatroute -->|stream| api
  api --> db
  api --> anthropic
  api --> azure
  api --> iem
  cron -->|POST /api/internal/poll + secret| api
  api --> nws
  api --> resend
  gha -->|python -m app.worker --daily| db
  gha --> ncei
  gha --> resend
  user -.->|radar frames, basemap tiles| iem
```

| Piece | Technology | Where it runs |
|---|---|---|
| Frontend | Next.js 16 (App Router, React 19, TypeScript), Tailwind 4, shadcn/Base UI, MapLibre GL, zustand, GSAP | Vercel project with root `frontend/` |
| API | FastAPI (Python 3.12, uv), SQLAlchemy 2 + Alembic, psycopg 3, httpx, Anthropic SDK | Vercel Python function, project root `backend/`, entrypoint `app.main:app`, region `iad1` |
| Database | PostgreSQL 17 (Supabase free tier) | Supabase project in us-east-1, reached through the transaction pooler (port 6543) |
| 10-minute job | NWS poll + notification emails | `POST /api/internal/poll`, called by cron-job.org with `Authorization: Bearer <CRON_SECRET>` |
| Daily job | NOAA weather refresh (last 45 days) + long-term band check + emails | `.github/workflows/daily-jobs.yml` runs `python -m app.worker --daily` with `ENVIRONMENT=worker` |
| CI | ruff + pytest; eslint + tsc + `next build` | `.github/workflows/ci.yml` on every push and pull request |

The API and the database sit in the same AWS region (Washington DC / North Virginia): an agent turn makes several
database round trips, and each one cost ~300 ms against the original Singapore database (D-43).

Locally the same code runs as three processes: `uvicorn app.main:app`, `pnpm dev`, and optionally
`python -m app.worker` (a loop doing the 10-minute and daily work). Without `DATABASE_URL` the API uses a SQLite file.

## Backend modules

```
backend/app/
  main.py               app factory: CORS, routers, /health
  config.py             settings from env; fails closed in production (D-31); "worker" mode for jobs
  auth.py               shared-password gate: HMAC-signed httpOnly cookie, login rate limit (D-21)
  db.py, models.py      SQLAlchemy engine (pooler-aware) and the 12 tables; Alembic migrations in migrations/
  api/                  HTTP routes: strategic, operational, storms, chat (SSE), speech, internal (cron)
  scoring/              the deterministic risk engine and methodology version (risk-scoring.md)
  services/strategic.py strategic view: scores, ranks and bands for any weights
  operational/          NWS poller, operational scoring with hysteresis, freshness
  history/              daily weather observations (NCEI) and NWS warning history (IEM)
  storms.py             hurricane track history and shared-storm exposure (HURDAT2 snapshot)
  strategic_alerts.py   daily long-term band-change check (D-53)
  notify.py             renders and emails pending notifications through Resend
  agent/                the chat agent: prompt, tools, runner (tool loop), grounding check, sources
  worker.py             the scheduled work: poll_and_notify(), daily(), and the local loop
```

Static inputs are files in the repository, read at runtime: `backend/data/hubs.csv` (the 40 hubs),
`backend/data/snapshots/hubs_probe_2026-12-06.json` (the frozen hazard indicators behind the long-term scores) and
`storms_100km_2026-12-06.json` (hurricane passes). Their build scripts and probes are in `backend/scripts/` and
`research/`.

### Tables

| Table | Holds | Written by |
|---|---|---|
| `hubs`, `strategic_inputs` | the 40 hubs and their hazard indicators | seed (from the snapshot) |
| `strategic_runs` | the last long-term bands per hub, for change detection | daily job |
| `nws_alerts`, `hub_alerts` | active NWS alerts and which hub each one touches | 10-minute poll |
| `operational_status`, `operational_history` | each hub's live level and its history | 10-minute poll |
| `notifications` | level and band changes (bell + email) | poll, daily job; `emailed_at` set by notify |
| `conversations`, `messages` | chat history, verbatim (append-only) | chat |
| `usage_daily` | tokens and speech used per UTC day, for the caps | chat, speech |
| `daily_obs` | GHCN-Daily observations per station and day (585k rows, most of the 81 MB) | daily job, backfill script |

## Main flows

**Dashboard.** The page loads `/api/strategic` (scores, ranks and bands for the selected weights; recomputed per
request from the inputs, so custom weights are instant) and `/api/operational` (levels and active alerts, plus a
`stale` flag when the last successful poll is over 30 minutes old). The map draws hubs, alerts and NEXRAD radar frames
from the Iowa Environmental Mesonet, on keyless OpenFreeMap tiles.

**Chat.** The browser posts to `/api/chat` on the frontend's own domain. A Next.js route handler pipes the request to
the API and streams the Server-Sent Events back unbuffered (D-40), so the session cookie stays first-party. The API
runs a manual streaming tool loop with Claude (`claude-opus-5-5`, adaptive thinking, strict tool schemas; D-33) over 11
tools: `rank_hubs`, `get_hub_risk`, `compare_hubs`, `what_if_weights`, `get_active_alerts`, `get_storm_history`,
`shared_storms`, `get_weather_history`, `get_alert_history`, `explain_methodology`, `show_on_dashboard`. Tools return
precomputed, display-ready numbers; the model never calculates or ranks (D-15). After the answer, a deterministic check
verifies every number against the tool results and asks the model to repair once if one is not grounded (D-34, D-47).
Data cards and source lists are built from tool results, not from model text (D-37, D-49). Every message is stored
verbatim; prompt caching covers the system prompt and the conversation tail (D-42). A daily token cap stops chat and
voice when reached.

**Voice.** `/api/speech/stt` and `/api/speech/tts` proxy Azure AI Speech (the key stays on the server), English and
Hebrew, with daily caps (D-44).

**Alerts.** Every 10 minutes the poll fetches active NWS alerts for every hub's forecast zone and county, scores each
hub (each event type counted once, hysteresis on the way down), stores the level, and creates a notification when a
level changes (the first observation is a silent baseline, D-45). Once a day the job refreshes recent weather
observations and compares each hub's long-term bands with the last run (D-53). Pending notifications appear in the
bell and are emailed through Resend.

**Product tour.** "Take a Tour" plays a HeyGen avatar video per language, pausing after each step and highlighting the
part of the interface being described ([product-tour.md](product-tour.md)). It runs entirely in the browser.

## Security model

- One shared app password (A-5). Login sets an httpOnly, `Secure` (production), `SameSite=Lax` cookie holding only a
  signed expiry. Every `/api` route except login, session and health requires it.
- The API refuses to start in production without `APP_PASSWORD`, `DATABASE_URL` and a real `SESSION_SECRET` (D-31).
  `ENVIRONMENT=worker` (the daily job) needs only `DATABASE_URL`, and the API refuses to start in that mode.
- `/api/internal/poll` is outside the cookie gate. It requires `Authorization: Bearer <CRON_SECRET>` (constant-time
  comparison) and returns 404 while `CRON_SECRET` is unset.
- All third-party keys stay on the server, in Vercel or GitHub settings. None reach the browser.
- Row-level security is on for every table in the new database, with no policies, so Supabase's public Data API
  exposes nothing. The app connects as the table owner, which RLS does not restrict.
- Daily caps bound AI and speech spend.

Details, findings and open items: [security-review.md](security-review.md).

## Testing and evaluation

- `backend/tests/` (pytest, SQLite, no keys): scoring, API, agent runner with a scripted model, grounding, history
  tools, operational polling, deployment pieces. Runs in CI.
- `backend/evals/` (real model, billed): 21 conversations, 31 turns, covering tool choice, grounding, follow-ups,
  Hebrew, dashboard weights, out-of-scope questions and "a score is not a probability". `uv run python -m evals.run`;
  see [agent-reliability.md](agent-reliability.md) §6.
- Frontend: eslint, TypeScript and a production build in CI.
