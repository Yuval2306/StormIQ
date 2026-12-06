# StormIQ

StormIQ is an AI-assisted weather-risk platform for a US logistics network of 40 distribution hubs. It combines:
- a **strategic lens**: decades of hazard records, used to prioritize investment
- an **operational lens**: live NWS alerts, covering the next 72 hours
- a bilingual (English/Hebrew) chat agent that explains the scores and can drive the dashboard

All scores and rankings are computed deterministically by our code. The LLM never computes or ranks.

| Area | Where |
|---|---|
| Risk methodology v1 (normalization, weights, missing data, uncertainty, limitations) | [docs/risk-scoring.md](docs/risk-scoring.md) |
| Decisions and assumptions | [docs/decisions.md](docs/decisions.md) |
| Hubs | [docs/hubs.md](docs/hubs.md), [backend/data/hubs.csv](backend/data/hubs.csv) |
| Agent contracts, grounding and evals | [docs/agent-reliability.md](docs/agent-reliability.md), [evals/cases.yaml](evals/cases.yaml) |
| Data sources | [docs/data-sources.md](docs/data-sources.md) |
| Planning conversation | [docs/conversation/conversation-log.md](docs/conversation/conversation-log.md) |
| Research probes and the frozen data snapshot | [research/](research/) |

## Layout
```
backend/   FastAPI · Python 3.12 · uv     (Railway)
frontend/  Next.js · TypeScript · pnpm    (Vercel)
docs/      design docs
evals/     agent evaluation cases
research/  data probes used to design the methodology
```

## Run locally
```powershell
cd backend; uv run uvicorn app.main:app --reload --port 8000
```
```powershell
cd backend; uv run pytest -q
```
```powershell
cd frontend; pnpm dev
```

Copy `backend/.env.example` to `backend/.env`. Every key is optional locally: features whose key is missing stay off.

## Accounts and keys (owner: project lead)
Create these yourself and paste each value into `backend/.env` locally, or into the hosting dashboards. **Never paste keys into the chat.**

| Service | What to create | Env var(s) | Free tier notes |
|---|---|---|---|
| Anthropic Console | An API key, or `ant auth login` for local dev | `ANTHROPIC_API_KEY` | Pay-as-you-go; we cap daily tokens |
| Azure AI Speech | A Speech resource (F0 free tier) | `AZURE_SPEECH_KEY`, `AZURE_SPEECH_REGION` | F0: 5 h STT + 0.5 M TTS characters per month |
| Supabase | A project; copy the **Session pooler** connection string | `DATABASE_URL` | Free project pauses after a week of inactivity |
| Resend (email alerts) | An API key, plus a sender: a verified domain, or the test sender (delivers only to your own address) | `RESEND_API_KEY`, `ALERT_EMAIL_FROM`, `ALERT_EMAIL_TO` | 3,000 emails per month |
| Railway | An account linked to GitHub | — | Hosts the API and the alert scheduler |
| Vercel | An account linked to GitHub | — | Hosts the frontend |
| GitHub | A private repo | — | — |
| (you choose) | The app password and a long random session secret | `APP_PASSWORD`, `SESSION_SECRET` | — |
