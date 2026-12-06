# StormIQ — Architecture & Stack Proposal

**Status: proposal for discussion. Nothing here is decided until we agree on it.** Written 2026-12-06.
See also: [data-sources.md](data-sources.md).

---

## 1. Guiding principles

1. **Code computes, the LLM explains.** Every score, rank and number comes from deterministic Python. The agent only calls read-only tools and narrates their output.
2. **Two lenses, kept separate.** *Strategic risk* uses long-term history and drives investment priority. *Operational risk* uses live alerts and conditions and drives "what needs attention now". They have different data, refresh rates and audiences.
3. **Precompute and snapshot.** Historical scoring runs at ingest time. Live data is polled in the background into snapshots. User requests never wait on a government API.
4. **Bilingual from line one.** English is the default and Hebrew is fully supported, including RTL. The agent replies in the user's language.
5. **Boring infrastructure.** Every component must name the job it does. No Redis, Kafka or microservices unless something needs them.

---

## 2. Recommended stack

| Layer | Recommendation | Why | Alternative considered |
|---|---|---|---|
| Backend | **Python 3.12 + FastAPI**, Pydantic v2, `uv` | Pydantic models double as API schemas *and* agent tool schemas. Async I/O suits polling and SSE. OpenAPI generates TypeScript types for the frontend. | Django (heavier, ORM-centric); Litestar (smaller ecosystem). **FastAPI agrees with your instinct.** |
| Frontend | **Next.js (App Router) + TypeScript**, used as a UI only | Your experience matters on a 24h clock. `next-intl` handles `/en` and `/he` routing, and Vercel deploy is easy. **All business logic stays in FastAPI**, with no logic in Next API routes. | **Vite + React SPA** is leaner. The map and charts are client-only anyway, so SSR adds little, and there's one less server. A good option if you prefer minimalism over familiarity. |
| UI kit | **Tailwind + shadcn/ui (RTL mode)** | shadcn has had first-class RTL since Jan 2026: `rtl: true` in `components.json` plus `DirectionProvider`. | Mantine (good RTL, heavier look-and-feel lock-in). |
| Map | **MapLibre GL** (`react-map-gl`) + free vector tiles (no key) | Open source with no token billing. Handles county choropleths, hub markers, hurricane tracks and alert polygons. | Mapbox (paid token); `react-simple-maps` (simpler, less impressive). |
| Charts | **Recharts via shadcn charts** | Matches the design system. Enough for bars, area, radar and scatter. | ECharts (more power, more weight). |
| Data fetching | **TanStack Query** + **SSE** for live push | Cache/stale handling on the client, and a server push when snapshots change. | WebSockets (bidirectional, which we don't need). |
| Animation | **GSAP** (`@gsap/react` `useGSAP`) | See §8. | Motion (Framer). |
| Database | **PostgreSQL 16** (Docker locally, Neon/Supabase hosted) | See §3. | MongoDB (strong second choice), SQLite. |
| LLM | **Claude Opus 5.5** via the Anthropic Python SDK (Messages API + Tool Runner) | See §4. | Managed Agents (see §4.1). |
| Evals | **pytest** (deterministic) + **DeepEval** (agent) | Already installed. | — |
| Local dev | **Docker Compose** (postgres, api, web) | Docker 28 is installed. One command to run everything. | — |

**Deferred tool picks that now apply** if we choose Next.js + shadcn: the official **shadcn skill** and the **Vercel plugin**. Install them only if we confirm this stack.

---

## 3. Database: MongoDB vs PostgreSQL vs SQLite

**Scale decides nothing here.** Expected volume: ~25–100 hubs, about 3,200 NRI county rows, about 55k HURDAT2 track points, ~1M GHCN daily rows for hub stations, plus chat transcripts. Any of the three handles that easily.

**The deciding fact is that scoring runs in Python at ingest.** The database stores results, snapshots and chats. It is not an analytics engine. These are the real queries:

| # | Query | Postgres | MongoDB | SQLite |
|---|---|---|---|---|
| Q1 | Rank hubs by weighted composite (user weights, lens, hazard filter) | `ORDER BY` over a hub×hazard table, trivial | Aggregation pipeline, fine | Trivial |
| Q2 | Hub detail: profile + 4 hazard scores + inputs + climatology series + active alerts | Joins across 4–5 small tables | One hub doc with embedded scores (natural fit) + an alerts lookup | Joins |
| Q3 | Climatology trend: snow days/yr, ≥100°F days/yr per hub over 30 yrs | `GROUP BY year`, window functions | `$group` pipeline, more verbose | `GROUP BY` |
| Q4 | Upsert NWS alerts by ID, mark cancelled/expired, list active per hub | `INSERT … ON CONFLICT`, partial index | `updateOne(upsert)`, natural | Fine for single writer |
| Q5 | Store/load a conversation's message history verbatim | JSONB column, fine | Document, natural fit | JSON text |
| Q6 | (Future) analysts query from BI tools such as Excel, Power BI or Metabase | **Native SQL connectors** | Needs BI connector | File-based |

**Recommendation: PostgreSQL**, without PostGIS. Distances, such as hurricane passes within 150 km, are computed in Python at ingest, so no runtime geo query needs it.
- The government data arrives as fixed tabular schemas, and rankings and comparisons are naturally relational.
- JSONB covers the document-shaped parts (chats, raw API payloads).
- SQL makes the analytics BI-friendly later.

**MongoDB is a legitimate second choice.** Hub profiles and chats are document-shaped, and you're fast with it. Its weak spots are Q3 and Q6. It wouldn't be a risky choice, just a slightly worse fit. SQLite is the zero-ops option, but it's awkward with a background writer plus API readers and on hosted deploys.

ORM: **SQLModel** (Pydantic + SQLAlchemy) + Alembic migrations.

---

## 4. AI agent architecture

### 4.1 Surface
- **Recommended: Messages API + SDK Tool Runner (Python), hosted inside FastAPI.**
  - Our tools are fast, read-only queries against our own database. Executing them in-process keeps latency low and the code simple.
  - Streaming goes straight to the browser over SSE.
- **Alternative: Claude Managed Agents** (Anthropic's default recommendation for agents).
  - Anthropic hosts the agent loop and a per-session container. It's in beta, bills session runtime on top of tokens, and keeps session history until deleted.
  - Our custom tools would still run in our backend: the session pauses, we execute the tool, and we send the result back. That adds a network hop per tool call and provides a sandbox we don't need. I'd skip it here, but it's your call.

### 4.2 Tools (read-only, `strict: true`, Pydantic schemas)
| Tool | Returns |
|---|---|
| `list_hubs(filters)` | IDs, names, region, both lens scores |
| `rank_hubs(lens, hazard?, weights?, top_n)` | Ordered list + score breakdown (deterministic) |
| `get_hub_risk(hub_id, lens)` | Per-hazard scores, rating band, **inputs used**, data freshness |
| `compare_hubs(hub_ids[2–4], lens)` | Side-by-side table, differences highlighted by code |
| `get_active_alerts(hub_id? / region?)` | Normalized NWS / NWPS / NHC items |
| `get_hazard_history(hub_id, hazard, years)` | Yearly series (snow days, heat days, hurricane passes, declarations) |
| `explain_methodology(hazard?)` | Static, versioned methodology text + sources |
| `show_on_dashboard(action, hub_ids, lens?)` | **Client-side UI action**: highlight on map, open compare, switch lens. Executed by the frontend. |

Tool outputs are **language-neutral**: codes, numbers and ISO dates. Hazard names come from a fixed EN/HE glossary, not free translation.

### 4.3 Model settings
- `claude-opus-5-5`, adaptive thinking (always on for this model).
- **Effort set explicitly.** Start at `low` for chat, since tools do the heavy lifting; raise it only if evals show a quality gain. The model default is `medium`.
- Forced `tool_choice` (`any`/`tool`) returns a 400 on this model. We use `auto` + `strict` tools + prompt instructions.
- Thinking display defaults to *omitted*. Our server emits its own **tool-status events** ("Checking active alerts for Houston…") so the chat never looks stalled.
- Handle `stop_reason: "refusal"` and enable server-side `fallbacks: "default"`.

### 4.4 Structured outputs: where yes, where no
- **Yes:** strict tool inputs, and **one-shot generators** via `messages.parse()` into Pydantic models. Examples: a "hub briefing" card (headline, top risks, recommended actions) or an executive summary for compare view.
- **No:** the streamed chat turn stays free prose. Forcing JSON there would break streaming UX. UI changes go through the `show_on_dashboard` tool instead.
- **Citations are deterministic.** The server knows which tools ran and which sources fed them, so it attaches source chips ("FEMA NRI Dec 2025 · NOAA GHCN") itself. The LLM never invents them.

### 4.5 Conversation context management
- Store each conversation **append-only and verbatim**, saving `response.content` including tool and thinking blocks. Opus 5.5 binds thinking blocks to the exact prior history, so editing history breaks them.
- Freeze `system` + `tools` for the session.
- Per-turn dashboard context ("user is viewing Houston, Now lens, Hebrew UI") is appended as a mid-conversation `role: "system"` message. It is never edited into the system prompt.
- Long chats: server-side **context editing** (`clear_tool_uses`) trims old tool results. Analyst chats are short, so compaction likely isn't needed.
- Language: the agent replies in the language of the user's latest message. The UI locale is only a tiebreaker for language-ambiguous input such as a bare hub name.

### 4.6 Guardrails & quality
- System prompt rules: answer only about hub weather risk; never state a number not present in a tool result; say "no data" rather than guess.
- **Deterministic grounding check** (pytest/DeepEval custom metric): every number in the answer must appear in that turn's tool outputs. Hebrew and English test sets.
- DeepEval: tool-correctness (did it call `compare_hubs` for a comparison?), answer relevancy, language match.

---

## 5. Risk model: two lenses

### Strategic risk (investment prioritization), refreshed at ingest
| Hazard | Inputs (all precomputed per hub) |
|---|---|
| Hurricane | HURDAT2 hurricane-strength passes within 150 km since 1950 (per decade); NRI `HRCN_AFREQ`, `HRCN_ALR_NPCTL` |
| Flooding | NRI `IFLD_AFREQ` / `IFLD_ALR_NPCTL` (+ `CFLD` coastal); FEMA flood declaration count; nearest gauge flood-stage exceedances (stretch) |
| Snow / winter | GHCN: avg days/yr with snowfall ≥ 2" and ≥ 6", max 3-day snowfall; NRI `WNTW_AFREQ` |
| Extreme temperature | GHCN: avg days/yr ≥ 100°F and ≤ 10°F (30-yr); NRI `HWAV_AFREQ`, `CWAV_AFREQ` |

- Each input is normalized to a percentile across our hubs (0–100). Hazard score = documented weighted mean. Composite = analyst-adjustable weights, default equal.
- Results go into **5 rating bands** (Very Low → Very High), matching the NRI/industry convention.
- We use NRI **frequency and loss-rate** fields, *not* the exposure-weighted `*_RISKS` scores, which mostly measure county size. Storm Events stays context-only because of its gaps.

### Operational risk (now), refreshed every few minutes
- **NWS alerts.** One national `alerts/active` call per cycle, matched locally against each hub's stored forecast zone + county code.
  - Verified 2026-12-06: 5 of 10 test hubs had live alerts, matched via `affectedZones`.
  - Event severity maps to points via a fixed table: Warning > Watch > Advisory, Extreme > Severe > Moderate.
- **NWPS gauge status** at the hub's nearest gauge: action/minor/moderate/major.
- **NHC**: active-storm distance to hub.
- Output is a score 0–100 + level (Normal / Elevated / High / Critical), with the contributing items listed.
- **Alert lifecycle:** upsert by alert ID; handle `Update`/`Cancel` via `references`; expire on `expires`/`ends`; keep history for a "last 7 days" view.
- **Replay fixtures:** recorded alert snapshots, such as a real hurricane week, let us demo and test the "Now" lens when the live weather is quiet.

### Alert mechanism (to users)
- MVP: in-app only. When a hub's operational level rises, the server pushes over SSE. The UI shows a toast, the map marker pulses, and the alerts feed updates.
- Rules are deterministic: level thresholds plus specific event types such as Hurricane Warning, Flash Flood Warning, Winter Storm Warning and Extreme Heat Warning.
- Stretch: email/Slack webhooks and per-user subscriptions.

---

## 6. Caching (each layer names its job)

| Layer | What | TTL / trigger |
|---|---|---|
| Historical data | Ingested once by CLI scripts into Postgres | Manual re-run |
| Live snapshots | Background poller (asyncio task in FastAPI lifespan, or APScheduler) writes snapshots | NWS alerts 2 min · NHC 10 min · NWPS 15 min |
| Computed rankings | In-process TTL cache keyed by (lens, weights) | Invalidated on new snapshot |
| HTTP | ETag / Cache-Control on read endpoints | — |
| Client | TanStack Query `staleTime` + SSE invalidation | — |
| LLM | Prompt caching on the frozen system prompt + tools (Opus 5.5 minimum cacheable prefix: 512 tokens) | Automatic |

**No Redis:** a single API instance doesn't need a shared cache. Revisit if we scale horizontally.

---

## 7. Product research → design ideas

**Caveat:** the competitor findings below come from vendor marketing pages and press releases. I could not verify the actual UIs.

| Product | What stands out | Idea for StormIQ |
|---|---|---|
| **FourKites** (logistics visibility) | Global map view with weather filters over live shipments; automated alerts when loads enter disrupted areas; recommendation engine mixing history + live weather | Map with weather layer toggles; "what to do" suggestions per hub (agent-generated, grounded) |
| **Tomorrow.io / DTN** (weather intelligence) | Per-location **custom thresholds** turned into plain-language "insights" with severity ("Expect delays: low visibility"); 40–50+ monitored parameters | Operational lens shows *insights*, not raw readings: "Winter Storm Warning — expect hub slowdown Thu–Fri" |
| **Everstream** (supply-chain risk) | Facility-level climate risk scores with long-horizon projections; curated event dashboards | Strategic lens per hub with trend direction (is it getting worse?) |
| **XDI / Jupiter / First Street** (physical climate risk) | Portfolio → asset drill-down; **5 rating bands**; per-hazard breakdown; emphasis on auditable methodology | Portfolio overview → hub detail; rating bands; a "How is this calculated?" panel on every score |
| **FEMA NRI map** (public) | County choropleth by hazard with a score/rating legend | Choropleth backdrop of county hazard frequency behind hub markers |

### Proposed experience (combining your idea with the above)
1. **Portfolio overview.**
   - US map: hubs sized by importance, colored by the active lens.
   - Optional county hazard layer and hurricane-track overlay.
   - Lens toggle: **Strategic ↔ Now**.
2. **Rankings panel.**
   - Sortable hub list with rating-band chips per hazard.
   - **"What matters to us" weight sliders** re-rank live (deterministic), with GSAP Flip animating the reorder.
3. **Risk matrix.** A scatter of Strategic (x) vs Now (y), a 2×2 that instantly shows "chronically exposed" vs "in trouble today".
4. **Hub detail.**
   - Hazard breakdown, 30-year trend charts and the active alerts timeline.
   - A "How is this calculated?" panel listing inputs and sources.
5. **Compare view.** 2–4 hubs side by side.
6. **AI analyst chat** (docked panel).
   - Answers drive the dashboard ("compare Houston and Memphis" → the compare view opens).
   - Every answer carries source chips. Suggested starter questions are shown in the user's language.
7. **Live alerts feed** with an SSE push toast and data-freshness indicators everywhere ("NWS · updated 1 min ago").

---

## 8. GSAP: official skills

The official repo is `greensock/gsap-skills`. It contains 8 pure-markdown skills and is installable as a plugin. All GSAP plugins, including SplitText and MorphSVG, are free for commercial use since the Webflow acquisition.

| Skill | Use here? |
|---|---|
| `gsap-react` (`useGSAP`, cleanup) | **Yes**, essential with Next.js |
| `gsap-core`, `gsap-timeline` | **Yes**: entry choreography, chat/tool-status sequences |
| `gsap-plugins` (Flip, DrawSVG, SplitText) | **Yes**: Flip for re-ranking, DrawSVG for hurricane tracks, SplitText for headline |
| `gsap-performance` | **Yes**: keeps the map + charts at 60fps |
| `gsap-utils` | Optional (mapRange/clamp for score → color/size) |
| `gsap-scrolltrigger` | Probably not, since a dashboard isn't scroll-driven (maybe a landing page) |
| `gsap-frameworks` | No (Vue/Svelte) |

**Bounded role:** GSAP is for meaningful motion only: lens transitions, ranking reorder, alert pulses, number count-ups and track drawing. Every animation respects `prefers-reduced-motion`. In RTL, horizontal offsets flip sign.

---

## 9. Bilingual / RTL specifics
- `next-intl` with `/en` (default) and `/he`; all strings in message files.
- `<html lang dir>` per locale; shadcn RTL mode; Tailwind logical utilities (`ms-`, `pe-`, `start-`).
- Hebrew font: Heebo or Assistant, paired with Inter.
- Numbers, units and hub codes are wrapped in `<bdi>`/LTR isolation. Time-series charts stay left-to-right, as is standard in Hebrew data UIs.
- Hazard and band names come from a reviewed EN/HE glossary shared by the UI and the agent prompt.
- Dates and numbers are formatted with `Intl` per locale.
- Evals run in both languages.

---

## 10. Build order & cut line (24h)

| # | Phase | Est. |
|---|---|---|
| 0 | Scaffold: monorepo, Docker Compose, CLAUDE.md, CI-lite (ruff, pyright, pytest, tsc) | 1h |
| 1 | Hub seed + historical ingest (NRI, GHCN, HURDAT2, OpenFEMA) + **strategic scoring with unit tests** | 4h |
| 2 | Live poller (NWS, NWPS, NHC) + operational scoring + replay fixtures | 2.5h |
| 3 | FastAPI read endpoints + SSE + generated TS types | 2h |
| 4 | Dashboard: map, lens toggle, rankings, hub detail, compare, EN/HE + RTL | 6h |
| 5 | Agent: tools, streaming chat, tool-status events, `show_on_dashboard`, bilingual | 4h |
| 6 | Evals (grounding + DeepEval, EN/HE), GSAP polish, README | 2.5h |
| **— MVP cut line —** | | **22h** |
| Stretch | Weight sliders, risk matrix, briefing cards, county choropleth layer, hosted deploy, email alerts | as time allows |

---

## 11. Decisions needed
1. Frontend: **Next.js** (familiar) or **Vite SPA** (leaner)?
2. Database: **PostgreSQL** (recommended) or **MongoDB**?
3. Agent surface: **Messages API in FastAPI** (recommended) or **Managed Agents**?
4. **Hubs:** how many, real locations or a demo seed (e.g. ~30 major US logistics metros), and should analysts be able to add/edit them?
5. Deployment target for the demo: local Docker only, or hosted (e.g. Vercel + Render/Railway + Neon)?
6. Install now: GSAP skills, shadcn skill, Vercel plugin (if Next.js)?
