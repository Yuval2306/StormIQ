# StormIQ — Decision Log

The newest decisions are at the top. Each entry states the decision, why it was made and its status. Assumptions are listed at the end.

## Accepted 2026-12-06 (third planning round)

| # | Decision | Rationale / notes |
|---|---|---|
| D-20 | **Hosting:** Vercel (Next.js frontend), Railway (FastAPI API + always-on scheduler worker), Supabase (PostgreSQL) | The scheduler needs an always-on process, which Railway provides; Supabase gives managed Postgres with a free tier and no compute autosuspend surprises for the poller |
| D-21 | **Access:** a single shared app password (signed, httpOnly session cookie), plus a **daily AI usage cap** enforced server-side (tokens and voice characters) | Keeps the public deploy private and bounds cost. When the cap is reached, chat and voice switch off and the dashboard stays read-only |
| D-22 | **Alerts:** in-app (live via SSE) **and email** | Email sender to be confirmed (see "Accounts needed" in the README) |
| D-23 | **Voice:** Azure AI Speech for STT and TTS in English (`en-US`) and Hebrew (`he-IL`, Hila/Avri neural voices) | The transcript is shown and editable before sending. Hebrew accuracy is untested until we have keys |
| D-24 | **Extreme temperature is two hazards:** HEAT and COLD, scored separately | A single max(heat, cold) score hid the second hazard |
| D-25 | **Units follow the language:** imperial in English, metric in Hebrew, with a user toggle | Tools return both display strings, so the model never converts units |
| D-26 | **Private GitHub repository** | — |
| D-27 | **Hurricane search radius: 100 km** for both hurricane-force and tropical-storm-force passes | See risk-scoring §3, sensitivity table |
| D-28 | **Planning is closed; build now.** Remaining issues are handled during development and logged here | — |
| D-30 | The browser calls the API through **Next.js rewrites** (`/api/*` on the Vercel domain → Railway), so the session cookie is first-party | A cross-site cookie between the Vercel and Railway domains (`SameSite=None`) is blocked by Safari. **To verify during build:** that streaming chat (SSE) survives the proxy; the fallback is a direct call with a short-lived token |
| D-31 | **The API fails closed:** with `ENVIRONMENT` unset it requires `APP_PASSWORD`, `DATABASE_URL` and a real `SESSION_SECRET`, or it refuses to start | Prevents an accidentally public deploy |
| D-32 | **Dev and tests use SQLite**; production uses Supabase Postgres through the same SQLAlchemy models and Alembic migrations | Docker isn't running locally; JSON columns use JSONB on Postgres. SQLite drops time zones on datetimes (dev only) |
| D-33 | **Agent loop is a manual streaming tool loop** (no SDK tool runner), strict tool schemas, `tool_choice` auto, append-only verbatim history in Postgres | Needed for SSE events (tool status, dashboard actions), the grounding check and the repair turn. Forced `tool_choice` is rejected while thinking is on |
| D-34 | **Grounding repair uses a hidden, marked user message**; refusals end the turn with a polite message; **no server-side model fallbacks in v1** | A `system` message may not follow an assistant turn. Fallbacks complicate the verbatim history; refusal risk is low in this domain |
| D-35 | **Operational score counts each NWS event type once** and records whether the hub matched on zone or county | See risk-scoring §7 and §9 (PHX 98 → High) |
| D-36 | **Storm-level hurricane history and shared-storm exposure** (HURDAT2, within 100 km, since 1950). They are informational only and **feed no score**. Share = shared hurricane-force storms ÷ the smaller hub's hurricane-force count, null when that count is 0 | Built by `scripts/build_storm_history.py` from the probe's exact definitions. All 40 hubs reproduce the snapshot counts, which the build and a test both check. See risk-scoring "Storm history and shared-storm exposure" |
| D-37 | **Data cards are built from tool results, never from model prose.** After each successful tool in `CARD_TOOLS` the runner emits an SSE `card` event `{id, tool, input, data}` and stores it on the turn; the UI renders a chart per tool. Grounding checks the whole turn's text | Numbers in charts can't drift from the engine. The model is told cards render automatically, so it doesn't restate tables |
| D-38 | **`what_if_weights` is an agent tool** (feature C): per-hazard multipliers 0–5 on a preset, re-ranked through the same `strategic_view`, reporting rank and score moves | "What if flood mattered twice as much?" is answered deterministically. It doesn't change the scoring formula |
| D-39 | **Dev stand-in model** (`AGENT_DEV_MODEL=true`, development only, with no API key): plans tools by keyword and fills templates from real tool output | Lets the UI, cards and map be built and tested without spending tokens. Ignored when a key is set or outside development |
| D-40 | **Chat SSE goes through a Next.js route handler** (`src/app/api/chat/route.ts`) that pipes the upstream body; the other `/api/*` calls use rewrites | Verified locally: status steps, cards and text arrive incrementally. Resolves the D-30 open item for local dev; recheck once on Vercel |
| D-41 | **Frontend design system:** dark "Night" theme by default plus a light "Day" theme; the iris→cyan "agent light" is reserved for the agent's presence; risk uses a one-hue ordinal ramp and hubs a fixed 4-colour categorical order (both validated for colour-vision deficiency); Geist + Noto Sans Hebrew. Map: MapLibre globe with OpenFreeMap vector tiles, Terrarium hillshade and IEM NEXRAD radar frames, all keyless; hub names are HTML chips so Hebrew renders | MapLibre's worker is copied to `public/maplibre` at install (`scripts/copy-maplibre-worker.mjs`) because Turbopack serves the bundled worker with the wrong MIME type |
| D-42 | **Prompt caching on the whole conversation:** an explicit breakpoint on the system prompt (tools + system, ~6.7k tokens) plus top-level automatic caching on the conversation tail. The map follows data cards on its own, so the prompt tells the model to call `show_on_dashboard` only alongside data tools, never as an extra step | Measured: from the second model call on, ~90% of input is read from cache, including follow-up turns within 5 minutes; a comparison now takes 2 model calls instead of 3. Whole answers are **not** cached across users: the view context, history and live alerts differ per request |
| D-43 | **The turn keeps the transcript in memory** and writes each message through to Postgres (one session per step instead of a reload plus an insert) | Each database session cost ~1.2 s against the current Supabase region (ap-southeast-1, ~300 ms per round trip). Measured turn 36 s → 21 s and follow-up 25 s → 12 s locally. **Production must run the API in the same region as the database** |
| D-44 | **Voice is proxied through the API** (`/api/speech/tts`, `/api/speech/stt`, Azure REST, 16 kHz WAV recorded in the browser); the key never reaches the browser; daily caps on TTS characters and STT seconds; Markdown is stripped before speaking; SSML is escaped | Verified live: English and Hebrew TTS → STT round-trip matches exactly. The transcript lands in the composer for editing before sending (D-23) |
| D-45 | **The first observation of a hub is a silent baseline:** no notification when there is no previous status | Otherwise a fresh database or new deploy reports "Normal → High" for every hub already under alerts and emails each one. The 8 such rows from the first local poll were removed (never emailed) |
| D-46 | **Daily weather history per hub** (`daily_obs`, GHCN-Daily via the NCEI Access Data Service) for any hub, any date range from 1995-01-01 to the latest data, and conditions on TMAX/TMIN/PRCP/SNOW/SNWD. It is informational only and **feeds no score**. The worker re-fetches the last 45 days once per UTC day (NCEI lags ~6 days and revises recent values). Per hub, the existing temperature / snow / precipitation stations are used. Coverage per element and period: ≥ 90% ok, 50–90% reported with a warning, < 50% flagged `insufficient` with percentages, totals and normals withheld (raw day counts stay, next to days with data). A station whose data ends more than 10 days before the period end gets an explicit caveat; the worker retries a failed refresh hourly. Normals: the same calendar window in each year 1995–2024, using only years with ≥ 90% coverage, for periods under one year. mflag `P` (missing, presumed zero) and any quality-flagged value count as missing; trace (`T`) is 0 and counted separately | Specific-date questions ("how many snow days in Denver in 2025?") need daily observations; climatology and Storm Events can't answer them. See data-sources.md, GHCN-Daily section |
| D-47 | **Grounding allows product facts.** Numbers in the system prompt and the per-turn view context (e.g. the 72-hour operational window, today's date) count as sources, alongside tool results and the user's words. The repair instruction tells the model the user never saw the check, so a corrected answer no longer mentions "the correction". The badge names the figures it could not verify | A product definition ("next 72 hours") was flagged and the repair message leaked into the answer |
| D-48 | **Figures shown together add up.** Differences and ratios are computed from the displayed (rounded) values, per unit system; equal shown values are reported as `all_equal` instead of naming a "higher" hub; per-decade rates carry the exact count behind them (e.g. 11 hurricane-force storms in 76 seasons) | Reported: 1.4 vs 1.2 described as a 0.3 difference (unrounded 1.447 − 1.184). Regression tests cover every indicator × several value pairs and 15 hub pairs |
| D-49 | **Every answer lists its sources.** Built deterministically from each tool's inputs and outputs (never by the model): dataset, period and the exact records (weather stations, counties, NHC seasons, NWS products) with official links. Shown under the answer; "View data" lists every value each tool returned, with a JSON download. The model gets only dataset names and periods | Transparency and verifiability for analysts |
| D-50 | **NWS warning history** (`get_alert_history`): every warning / watch / advisory for the hub's location since 2005 from the Iowa Environmental Mesonet VTEC archive, queried by point so zone renumbering is handled by the archive's time-valid shapes. Counts by type, local days in effect, per year / month / season, latest products with links; cached 6 h; marine products excluded; outages are reported, not guessed. Informational, feeds no score. **Limitation:** a point lookup includes fire-weather zones and counts products for the whole zone or county containing the hub, not only the hub site | A zone-code lookup would silently miss years where NWS renumbered zones (13 of 40 hubs since 2010) |
| D-51 | **Storm record by season range** (`get_storm_history` `from_year` / `to_year`). Filtered counts are labelled and shown next to the full-record counts the score uses | "Since 2000" questions |
| D-52 | **Today's date is in the view context**, so "last year" / "last winter" resolve; the prompt tells the model to use the history tools for specific periods, state the exact dates and coverage, and never estimate withheld values | Reported: "What percentage of days in Denver last year had snowfall?" could not be answered |
| D-53 | **Long-term risk-change alerts:** once a day the worker compares each hub's bands (Overall under the default weights, and each hazard) with the last recorded run. A band that moved creates a `strategic_band` notification (bell + email, like operational level changes). The first run, and the first run after a methodology version change, is a silent baseline | Requested: risk-change alerts for long-term exposure, not only live NWS levels. Default weights so alerts don't depend on one user's dashboard setting |
| D-54 | **Stale live data is flagged, not hidden:** if the last successful NWS poll is over 30 minutes old (three missed polls), `/api/operational` returns `stale`, the app shows a banner with the last update time, and live tool results carry `live_data.warning`, which the agent must state first | Requested stale-data warnings. The last known levels stay visible because they are more useful than nothing |
| D-55 | **The agent follows the dashboard's weights:** the chat request carries the selected preset or custom weights. Overall scores from `rank_hubs`, `get_hub_risk`, `compare_hubs` and `what_if_weights` use them (`"dashboard"` preset), unless the user names a preset. Results state `weights_used` | Reported: the agent ignored the selected risk weights |
| D-56 | **Runnable eval suite** in `backend/evals/` (JSON cases, deterministic checks, real agent). It replaces the planning-phase `evals/cases.yaml`, which was never run. Alert-fixture replays and LLM-judged rubrics are out of scope for v1 | Requested: a reusable evaluation suite, kept simple |
| D-29 | Methodology v1.0.0 accepted with an explicit revision guardrail (changes only with a mechanism) and a limitations list (L1–L11) | [risk-scoring.md](risk-scoring.md) |

## Accepted earlier on 2026-12-06

| # | Decision | Notes |
|---|---|---|
| D-10 | **Stack:** Next.js + TypeScript (App Router), FastAPI (Python 3.12, uv), PostgreSQL | User decision |
| D-11 | **Agent:** runs in our backend on the Anthropic Messages API (`claude-opus-5-5`, adaptive thinking, explicit effort, strict tools); not Managed Agents | [agent-reliability.md](agent-reliability.md) |
| D-12 | **Two lenses:** strategic (long-term, investment) and operational (next 72 h); the agent can drive the dashboard | User liked both |
| D-13 | **40 hubs** with geographic and hazard diversity, including MIA, HOU, DEN and DFW | [hubs.md](hubs.md) |
| D-14 | **English + Hebrew** everywhere, RTL, English default; the agent answers in the user's language | — |
| D-15 | **Deterministic scoring.** The LLM never calculates or ranks | — |
| D-16 | **Absolute anchored normalization** (supersedes the proposal's percentile normalization) | A score must not change when hubs are added or removed |
| D-17 | **Data:** official free government sources only — NOAA NWS / NCEI / NHC, FEMA (OpenFEMA, NRI), USGS | [data-sources.md](data-sources.md) |
| D-18 | **Scheduled automatic alerts** when hub levels change (supersedes the proposal's in-app-only alerts) | risk-scoring §7 |
| D-19 | **Online deployment** (supersedes the proposal's local-only demo) | D-20 |

## Open items (handle during build)
- Login rate limiting must use the client IP from the proxy header (`X-Forwarded-For` from Vercel/Railway), not the proxy's own IP.
- The email provider is **Resend** (proposed by Claude, not yet confirmed by the user).
- Verify the judgment anchors at non-hub reference points (risk-scoring §2, L12).
- `architecture-proposal.md` is historical; this log and risk-scoring.md override it.

## Superseded
- architecture-proposal §5: percentile normalization → **D-16**.
- architecture-proposal: alerts in-app only → **D-18/D-22**.
- architecture-proposal: local demo only → **D-19/D-20**.
- Methodology draft: a single "extreme temperature" hazard → **D-24**.

## Assumptions (to revisit)
- **A-1:** hub coordinates are metro approximations, not facilities.
- **A-2:** contiguous US only.
- **A-3:** hazard weights reflect our judgment of logistics impact, not outage data.
- **A-4:** a 1995–2024 climatology represents current exposure; trends are not projected.
- **A-5:** analysts are trusted internal users behind one shared password; there are no per-user accounts in v1.
- **A-6:** the email recipients for alerts are a configurable list set by an admin through an environment variable.
