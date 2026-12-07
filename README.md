# StormIQ

StormIQ is an AI-assisted weather-risk platform for a US logistics network of 40 distribution hubs. It combines:
- a **strategic lens**: decades of hazard records, used to prioritize investment
- an **operational lens**: live NWS alerts, covering the next 72 hours
- a bilingual (English/Hebrew) chat agent that explains the scores and can drive the dashboard

All scores and rankings are computed deterministically by our code. The LLM never computes or ranks.

**Live app:** https://stormiq-ai.vercel.app (the password is in the submission email)

| Area | Where |
|---|---|
| One-page overview | [docs/StormIQ-overview.pdf](docs/StormIQ-overview.pdf) |
| Architecture as built | [docs/architecture.md](docs/architecture.md) |
| Deployment, scheduled jobs, rollback | [docs/deployment.md](docs/deployment.md), first launch: [docs/launch-checklist.md](docs/launch-checklist.md) |
| Security review | [docs/security-review.md](docs/security-review.md) |
| Product tour (HeyGen avatar, subtitles, timings) | [docs/product-tour.md](docs/product-tour.md) |
| Risk methodology v1 (normalization, weights, missing data, uncertainty, limitations) | [docs/risk-scoring.md](docs/risk-scoring.md) |
| Decisions and assumptions | [docs/decisions.md](docs/decisions.md) |
| Hubs | [docs/hubs.md](docs/hubs.md), [backend/data/hubs.csv](backend/data/hubs.csv) |
| Agent contracts, grounding and evals | [docs/agent-reliability.md](docs/agent-reliability.md), [backend/evals/](backend/evals/) |
| Data sources | [docs/data-sources.md](docs/data-sources.md) |
| AI-assisted development session (planning to deployment) | [docs/conversation/conversation-log.md](docs/conversation/conversation-log.md) |
| Research probes and the frozen data snapshot | [research/](research/) |

## Layout
```
backend/   FastAPI · Python 3.12 · uv     (Vercel Python function)
frontend/  Next.js · TypeScript · pnpm    (Vercel)
docs/      design, architecture, deployment and security docs
research/  data probes used to design the methodology
scripts/   conversation log and secret scan
.github/   CI and the daily scheduled job
```
Agent evaluation cases live in `backend/evals/`.

## Run locally
Prerequisites: Python 3.12 with [uv](https://docs.astral.sh/uv/), Node.js 22 with pnpm 10.

```powershell
cd backend; if (-not (Test-Path .env)) { Copy-Item .env.example .env }; uv run alembic upgrade head; uv run python -m app.seed
```
```powershell
cd backend; uv run python -m app.history.weather ingest --since 1995-01-01
```
```powershell
cd backend; uv run uvicorn app.main:app --reload --port 8000
```
```powershell
cd frontend; pnpm install; pnpm dev
```
Then open http://localhost:3000. These steps are for a fresh clone. The first command creates a local SQLite database (`backend/stormiq-dev.db`, used
while `DATABASE_URL` is blank) and loads the 40 hubs and their hazard inputs. The second loads the daily weather
history; it is optional (only the weather-history questions need it) and takes a while. Every key in `backend/.env`
is optional locally: features whose key is missing stay off (for example, the chat needs `ANTHROPIC_API_KEY`).

Optional, for live alerts: `cd backend; uv run python -m app.worker` polls NWS every 10 minutes and runs the daily
refresh (`--poll` or `--daily` runs one of them once).

## Tests and evaluations
```powershell
cd backend; uv run pytest -q
```
```powershell
cd backend; uv run python -m evals.run
```
`pytest` needs no keys (SQLite, scripted model). The eval suite runs 21 conversations (31 turns) through the real agent
and is billed: keep `DATABASE_URL` on a non-production database. CI runs the tests, lint, type checks and a frontend
build on every push.

## Deployment
Free tiers only: two Vercel projects (the app, and the API as a Python function, both in Washington DC), Supabase
Postgres in North Virginia, cron-job.org for the 10-minute alert poll and GitHub Actions for the daily job. See
[docs/deployment.md](docs/deployment.md).

## Automated alerts
Every 10 minutes cron-job.org calls the API's poll endpoint. The poll fetches active NWS alerts for every hub, scores
each hub with the deterministic operational model (Normal < 25 ≤ Elevated < 50 ≤ High < 75 ≤ Critical; going down a
level needs 2 consecutive runs more than 5 points below the threshold), and creates a notification when a hub changes
level. Each notification shows in the app's bell and is emailed once through Resend, in English and Hebrew, with the
NWS alert IDs that triggered it. The twice-daily GitHub Actions job does the same for long-term exposure bands after
the weather-data refresh. Details: [docs/risk-scoring.md](docs/risk-scoring.md), [docs/architecture.md](docs/architecture.md).

Two real emails from production (7 December 2026), shown here without the mail headers:

| Baltimore: Normal → Elevated (score 40.0) | Louisville: Elevated → Normal (score 8.0) |
|---|---|
| ![Baltimore alert email](docs/images/alert-email-baltimore.png) | ![Louisville alert email](docs/images/alert-email-louisville.png) |

**Current limitation:** emails are sent from Resend's shared test sender, which delivers only to
the Resend account owner's own address. So `ALERT_EMAIL_TO` is a single address and other recipients receive nothing.
Sending to a team needs a verified domain in Resend (free tier: one domain, 3,000 emails per month) and a
`ALERT_EMAIL_FROM` on that domain; no code change. In-app notifications are unaffected.

## Services and keys
Each key goes into `backend/.env` locally, or into the hosting settings in production ([docs/deployment.md](docs/deployment.md)).
Keys are never committed; `scripts/secret_scan.py` checks the whole history.

| Service | What to create | Env var(s) | Free tier notes |
|---|---|---|---|
| Anthropic Console | An API key, or `ant auth login` for local dev | `ANTHROPIC_API_KEY` | Pay-as-you-go; we cap daily tokens |
| Azure AI Speech | A Speech resource (F0 free tier) | `AZURE_SPEECH_KEY`, `AZURE_SPEECH_REGION` | F0: 5 h STT + 0.5 M TTS characters per month |
| Supabase | A project; locally the **Session pooler** URL (5432), in production the **Transaction pooler** URL (6543) | `DATABASE_URL` | Free project pauses after a week of inactivity |
| Resend (email alerts) | An API key, plus a sender: a verified domain, or the test sender (delivers only to your own address) | `RESEND_API_KEY`, `ALERT_EMAIL_FROM`, `ALERT_EMAIL_TO` | 3,000 emails per month |
| Vercel | An account linked to GitHub | — | Hosts the app and the API (Hobby) |
| cron-job.org | A free account | `CRON_SECRET` (in the request header) | Calls the alert poll every 10 minutes |
| GitHub | The repository; Actions secrets for the daily job | `DATABASE_URL`, `RESEND_API_KEY`, `ALERT_EMAIL_FROM`, `ALERT_EMAIL_TO` | Actions minutes are free for public repositories |
| (you choose) | The app password and a long random session secret | `APP_PASSWORD`, `SESSION_SECRET` | — |
