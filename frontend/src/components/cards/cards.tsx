"use client";

import { ArrowDownIcon, ArrowUpIcon, MapPinIcon, PanelRightOpenIcon, TriangleAlertIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useStore } from "@/lib/store";
import { BAND_NAME, dict, hazardName, LEVEL_NAME } from "@/lib/i18n";
import { bandOf, bandVar, fmt, hubVar, levelVar } from "@/lib/risk";
import { HAZARDS, type Band, type Card, type Hazard, type HazardOrAll, type Level } from "@/lib/types";
import { cn } from "@/lib/utils";
import { CardFrame, useHoverTip, useHubName } from "./card-frame";
import { AlertHistoryCard, WeatherHistoryCard } from "./history-cards";

/* eslint-disable @typescript-eslint/no-explicit-any */
type Any = any;

export function DataCard({ card }: { card: Card }) {
  switch (card.tool) {
    case "rank_hubs":
      return (card.data as Any).lens === "operational" ? <OperationalRankCard data={card.data} /> : <RankCard data={card.data} />;
    case "compare_hubs":
      return <CompareCard data={card.data} />;
    case "get_hub_risk":
      return <HubCard data={card.data} />;
    case "get_active_alerts":
      return <AlertsCard data={card.data} />;
    case "what_if_weights":
      return <WhatIfCard data={card.data} />;
    case "get_storm_history":
      return <StormCard data={card.data} />;
    case "shared_storms":
      return <SharedStormsCard data={card.data} />;
    case "get_weather_history":
      return <WeatherHistoryCard data={card.data} />;
    case "get_alert_history":
      return <AlertHistoryCard data={card.data} />;
    default:
      return null;
  }
}

function MapButton({ ids }: { ids: string[] }) {
  const lang = useStore((s) => s.lang);
  const focus = useStore((s) => s.focus);
  return (
    <Button variant="ghost" size="icon-sm" aria-label={dict[lang].showOnMap} onClick={() => focus(ids)}>
      <MapPinIcon />
    </Button>
  );
}

function BandPill({ band }: { band: Band | null }) {
  const lang = useStore((s) => s.lang);
  if (!band) return null;
  return (
    <span className="inline-flex items-center gap-1.5 text-xs text-muted-foreground">
      <span className="size-2 rounded-full" style={{ background: bandVar(band) }} />
      {BAND_NAME[band][lang]}
    </span>
  );
}

/** Horizontal bar on the fixed 0–100 scale: 4px rounded data-end, anchored at the baseline. */
function Bar({ value, color, thin }: { value: number | null; color: string; thin?: boolean }) {
  return (
    <div className={cn("relative w-full rounded-full bg-muted", thin ? "h-1.5" : "h-2")}>
      {value != null && (
        <div data-grow className="h-full rounded-full" style={{ width: `${Math.max(value, 1.5)}%`, background: color }} />
      )}
    </div>
  );
}

// ------------------------------------------------------------------ ranking
function RankCard({ data }: { data: Any }) {
  const lang = useStore((s) => s.lang);
  const setOpenHub = useStore((s) => s.setOpenHub);
  const setHovered = useStore((s) => s.setHovered);
  const name = useHubName();
  const t = dict[lang];
  const tip = useHoverTip();
  const haz = data.hazard as HazardOrAll;
  const rows: Any[] = data.hubs ?? [];
  return (
    <CardFrame
      title={`${hazardName(haz, lang)}: ${data.order === "lowest" ? "↓" : "↑"} ${rows.length}`}
      subtitle={t.scale}
      actions={<MapButton ids={rows.map((r) => r.hub_id)} />}
    >
      <ol className="flex flex-col gap-1">
        {rows.map((r) => (
          <li key={r.hub_id}>
            <button
              onClick={() => setOpenHub(r.hub_id)}
              onMouseEnter={() => setHovered(r.hub_id)}
              onMouseLeave={() => setHovered(null)}
              className="group grid w-full grid-cols-[2rem_minmax(0,9rem)_minmax(0,1fr)_3rem] items-center gap-3 rounded-xl px-2 py-2 text-start transition-colors hover:bg-muted/60"
              {...tip.bind(
                <div className="flex flex-col gap-1">
                  <span className="font-medium">{name(r.hub_id, r.name)}</span>
                  {r.confidence && <span>{t.confidence}: {r.confidence}</span>}
                  {r.tied_with?.length > 0 && <span>{t.tiedWith}: {r.tied_with.map((x: string) => name(x)).join(", ")}</span>}
                  {r.peak_hazard?.masked_by_composite && (
                    <span>{t.peakHidden(hazardName(r.peak_hazard.hazard, lang), fmt(r.peak_hazard.score))}</span>
                  )}
                </div>,
              )}
            >
              <span className="num text-sm text-muted-foreground">{r.rank_of_40}</span>
              <span className="truncate text-[15px] font-medium">
                {name(r.hub_id, r.name)}
                {r.peak_hazard?.masked_by_composite && (
                  <TriangleAlertIcon className="ms-1.5 inline size-3.5 -translate-y-px text-[var(--warn)]" aria-label="peak hazard hidden" />
                )}
              </span>
              <Bar value={r.score} color={bandVar(r.band)} />
              <span className="num text-end text-[15px] font-semibold">{fmt(r.score)}</span>
            </button>
          </li>
        ))}
      </ol>
      {tip.node}
    </CardFrame>
  );
}

function OperationalRankCard({ data }: { data: Any }) {
  const lang = useStore((s) => s.lang);
  const name = useHubName();
  const rows: Any[] = (data.hubs ?? []).filter((r: Any) => r.level !== "normal");
  const t = dict[lang];
  return (
    <CardFrame title={t.lensOperationalLong} subtitle={rows.length ? undefined : t.allClear} actions={<MapButton ids={rows.map((r) => r.hub_id)} />}>
      <ul className="flex flex-col gap-2">
        {rows.map((r) => (
          <li key={r.hub_id} className="grid grid-cols-[minmax(0,9rem)_minmax(0,1fr)_5rem] items-center gap-3">
            <span className="truncate text-[15px] font-medium">{name(r.hub_id, r.name)}</span>
            <Bar value={r.score} color={levelVar(r.level as Level)} />
            <span className="text-end text-sm font-medium" style={{ color: levelVar(r.level as Level) }}>
              {LEVEL_NAME[r.level as Level][lang]}
            </span>
          </li>
        ))}
      </ul>
    </CardFrame>
  );
}

// ------------------------------------------------------------------ comparison (small multiples, one axis)
function CompareCard({ data }: { data: Any }) {
  const lang = useStore((s) => s.lang);
  const name = useHubName();
  const t = dict[lang];
  const tip = useHoverTip();
  const hubs: Any[] = data.hubs ?? [];
  const s = data.strategic;
  if (!s) return null;
  const comp = s.COMPOSITE;
  return (
    <CardFrame
      title={hubs.map((h) => name(h.hub_id, h.name)).join(" · ")}
      subtitle={comp.statistically_tied ? `${t.overall}: ${t.tiedWith.toLowerCase()} (< 2.5)` : t.scale}
      actions={<MapButton ids={hubs.map((h) => h.hub_id)} />}
    >
      {/* headline numbers, one per hub, colour follows the hub */}
      <div className="mb-5 grid gap-3" style={{ gridTemplateColumns: `repeat(${hubs.length}, minmax(0,1fr))` }}>
        {hubs.map((h, i) => (
          <div key={h.hub_id} className="min-w-0">
            <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
              <span className="size-2 rounded-full" style={{ background: hubVar(i) }} />
              <span className="truncate">{name(h.hub_id, h.name)}</span>
            </div>
            <div className="num mt-1 text-[28px] font-semibold leading-none tracking-[-0.03em]">{fmt(comp.scores[h.hub_id])}</div>
            <BandPill band={comp.bands[h.hub_id]} />
          </div>
        ))}
      </div>
      <div className="flex flex-col gap-3">
        {HAZARDS.map((hz) => (
          <div key={hz} className="grid grid-cols-[4.5rem_minmax(0,1fr)] items-center gap-3">
            <span className="text-[13px] text-muted-foreground">{hazardName(hz, lang)}</span>
            <div className="flex flex-col gap-1">
              {hubs.map((h, i) => {
                const v = s[hz].scores[h.hub_id];
                return (
                  <div
                    key={h.hub_id}
                    tabIndex={0}
                    className="grid grid-cols-[minmax(0,1fr)_2.5rem] items-center gap-2 rounded outline-none focus-visible:ring-2 focus-visible:ring-ring"
                    {...tip.bind(
                      <span>
                        {name(h.hub_id)}: {hazardName(hz, lang)} {fmt(v)} ({s[hz].bands[h.hub_id] ? BAND_NAME[s[hz].bands[h.hub_id] as Band][lang] : "–"})
                      </span>,
                    )}
                  >
                    <Bar thin value={v} color={hubVar(i)} />
                    <span className="num text-end text-xs text-muted-foreground">{fmt(v)}</span>
                  </div>
                );
              })}
            </div>
          </div>
        ))}
      </div>
      {tip.node}
    </CardFrame>
  );
}

// ------------------------------------------------------------------ one hub
function HubCard({ data }: { data: Any }) {
  const lang = useStore((s) => s.lang);
  const setOpenHub = useStore((s) => s.setOpenHub);
  const name = useHubName();
  const t = dict[lang];
  const st = data.strategic;
  const op = data.operational;
  const id = data.hub.hub_id;
  return (
    <CardFrame
      title={name(id, data.hub.name)}
      subtitle={`${data.hub.state}`}
      actions={
        <Button variant="ghost" size="sm" onClick={() => setOpenHub(id)}>
          <PanelRightOpenIcon data-icon="inline-start" />
          {t.openHub}
        </Button>
      }
    >
      {st && (
        <>
          <div className="flex flex-wrap items-end gap-x-6 gap-y-2">
            <div>
              <div className="text-xs text-muted-foreground">{t.overall}</div>
              <div className="num text-[40px] font-semibold leading-none tracking-[-0.04em]">{fmt(st.composite.score)}</div>
            </div>
            <div className="flex flex-col gap-1 pb-1 text-[13px] text-muted-foreground">
              <BandPill band={st.composite.band} />
              <span className="num">
                {t.rank} {st.composite.rank} {t.of} {st.composite.of}
                {st.composite.range && ` · ${t.range} ${fmt(st.composite.range[0])}–${fmt(st.composite.range[1])}`}
              </span>
            </div>
          </div>
          {st.peak_hazard?.masked_by_composite && (
            <p className="mt-3 flex items-center gap-2 rounded-xl bg-[color-mix(in_oklab,var(--warn)_12%,transparent)] px-3 py-2 text-[13px]">
              <TriangleAlertIcon className="size-4 shrink-0 text-[var(--warn)]" />
              {t.peakHidden(hazardName(st.peak_hazard.hazard, lang), fmt(st.peak_hazard.score))}
            </p>
          )}
          <div className="mt-4 flex flex-col gap-2.5">
            {HAZARDS.map((hz) => {
              const h = st.hazards[hz];
              return (
                <div key={hz} className="grid grid-cols-[4.5rem_minmax(0,1fr)_2.75rem] items-center gap-3">
                  <span className="text-[13px] text-muted-foreground">{hazardName(hz, lang)}</span>
                  <Bar value={h.score} color={bandVar(h.band)} />
                  <span className="num text-end text-sm font-medium">{fmt(h.score)}</span>
                </div>
              );
            })}
          </div>
        </>
      )}
      {op && (
        <div className="mt-4 flex items-center justify-between rounded-xl bg-muted/60 px-3 py-2 text-[13px]">
          <span className="text-muted-foreground">{t.operationalNow}</span>
          <span className="font-medium" style={{ color: levelVar(op.level) }}>
            {LEVEL_NAME[op.level as Level][lang]}
            {op.alerts?.length ? ` · ${op.alerts[0].event}` : ""}
          </span>
        </div>
      )}
    </CardFrame>
  );
}

// ------------------------------------------------------------------ alerts
function AlertsCard({ data }: { data: Any }) {
  const lang = useStore((s) => s.lang);
  const name = useHubName();
  const t = dict[lang];
  const alerts: Any[] = data.alerts ?? [];
  const fmtTime = (iso: string | null) =>
    iso ? new Intl.DateTimeFormat(lang === "he" ? "he-IL" : "en-US", { weekday: "short", hour: "numeric", minute: "2-digit" }).format(new Date(iso)) : "–";
  return (
    <CardFrame title={`${t.alerts} · ${data.count}`} subtitle={alerts.length ? undefined : t.noActiveAlerts}
               actions={<MapButton ids={[...new Set(alerts.map((a) => a.hub_id as string))]} />}>
      <ul className="flex flex-col divide-y divide-border">
        {alerts.slice(0, 8).map((a, i) => (
          <li key={i} className="flex items-start gap-3 py-2.5 first:pt-0 last:pb-0">
            <span className="mt-1.5 size-2 shrink-0 rounded-full" style={{ background: a.points >= 70 ? "var(--destructive)" : a.points >= 40 ? "var(--warn)" : "var(--faint)" }} />
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-baseline justify-between gap-x-3">
                <span className="text-[15px] font-medium">{a.event}</span>
                <span className="text-xs text-muted-foreground">{name(a.hub_id)}</span>
              </div>
              <div className="num mt-0.5 text-xs text-muted-foreground">
                {fmtTime(a.onset)} → {fmtTime(a.ends)} · {a.matched_on === "county" ? "county-wide" : "forecast zone"}
              </div>
            </div>
          </li>
        ))}
      </ul>
    </CardFrame>
  );
}

// ------------------------------------------------------------------ what-if: slope chart, rank before → after
function WhatIfCard({ data }: { data: Any }) {
  const lang = useStore((s) => s.lang);
  const name = useHubName();
  const t = dict[lang];
  const tip = useHoverTip();
  const rows: Any[] = data.hubs ?? [];
  const changed = Object.entries(data.weights_after as Record<string, number>).filter(
    ([k, v]) => Math.abs(v - data.weights_before[k]) > 0.0005,
  );
  const n = Math.max(...rows.map((r) => Math.max(r.rank_before ?? 0, r.rank_after)), rows.length);
  const H = Math.max(rows.length * 30, 160);
  const y = (rank: number) => 14 + ((rank - 1) / Math.max(n - 1, 1)) * (H - 28);
  return (
    <CardFrame
      title={changed.map(([k, v]) => `${hazardName(k as Hazard, lang)} ${fmt(data.weights_before[k] * 100, 0)}% → ${fmt(v * 100, 0)}%`).join(" · ") || t.weights}
      subtitle={`${t.before} → ${t.after}`}
      actions={<MapButton ids={rows.map((r) => r.hub_id)} />}
    >
      <svg viewBox={`0 0 400 ${H}`} className="w-full" role="img" aria-label="Rank before and after">
        {rows.map((r, i) => {
          const up = (r.rank_change ?? 0) > 0;
          const down = (r.rank_change ?? 0) < 0;
          const color = up ? "var(--risk-4)" : down ? "var(--cyan)" : "var(--faint)";
          return (
            <g key={r.hub_id} {...tip.bind(<span>{name(r.hub_id)}: #{r.rank_before} → #{r.rank_after} ({fmt(r.score_before)} → {fmt(r.score_after)})</span>)}>
              <line x1={120} x2={280} y1={y(r.rank_before)} y2={y(r.rank_after)} stroke={color} strokeWidth={2} strokeLinecap="round" />
              <circle data-pop cx={120} cy={y(r.rank_before)} r={4} fill={color} />
              <circle data-pop cx={280} cy={y(r.rank_after)} r={4} fill={color} />
              <text x={110} y={y(r.rank_before) + 4} textAnchor="end" className="fill-muted-foreground text-[11px]">
                {r.rank_before} {name(r.hub_id)}
              </text>
              <text x={290} y={y(r.rank_after) + 4} className="fill-foreground text-[11px] font-medium">
                {r.rank_after} {name(r.hub_id)}
              </text>
              <rect x={0} width={400} y={Math.min(y(r.rank_before), y(r.rank_after)) - 8} height={Math.abs(y(r.rank_after) - y(r.rank_before)) + 16} fill="transparent" />
              {i === -1 && null}
            </g>
          );
        })}
      </svg>
      <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
        <span className="inline-flex items-center gap-1"><ArrowUpIcon className="size-3 text-[var(--risk-4)]" />{t.movedUp}</span>
        <span className="inline-flex items-center gap-1"><ArrowDownIcon className="size-3 text-[var(--cyan)]" />{t.movedDown}</span>
      </div>
      {tip.node}
    </CardFrame>
  );
}

// ------------------------------------------------------------------ storm record: year × closest distance
const CAT_R: Record<string, number> = { TS: 3.5, CAT1: 5, CAT2: 6, CAT3: 7.5, CAT4: 9, CAT5: 10.5 };

function StormCard({ data }: { data: Any }) {
  const lang = useStore((s) => s.lang);
  const showTracks = useStore((s) => s.showTracks);
  const name = useHubName();
  const t = dict[lang];
  const tip = useHoverTip();
  const storms: Any[] = data.storms ?? [];
  const W = 400, H = 150, x0 = 28, x1 = 392;
  const x = (yr: number) => x0 + ((yr - 1950) / (2026 - 1950)) * (x1 - x0);
  const y = (km: number) => 12 + (km / 100) * (H - 34);
  return (
    <CardFrame
      title={`${t.stormHistory}: ${name(data.hub_id, data.name)}`}
      subtitle={`${data.hurricane_force_count} hurricane-force · ${data.ts_force_count} ≥ tropical-storm force · ≤ ${data.radius_km} km · ${data.seasons ?? `${data.since_year}–`}`}
      actions={
        <Button variant="ghost" size="sm" onClick={() => showTracks(data.hub_id)}>
          <MapPinIcon data-icon="inline-start" />
          {t.showOnMap}
        </Button>
      }
    >
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Storms by year and closest distance">
        {[0, 50, 100].map((km) => (
          <g key={km}>
            <line x1={x0} x2={x1} y1={y(km)} y2={y(km)} stroke="var(--border)" />
            <text x={x0 - 4} y={y(km) + 3} textAnchor="end" className="fill-muted-foreground text-[9px]">{km}</text>
          </g>
        ))}
        {[1950, 1975, 2000, 2025].map((yr) => (
          <text key={yr} x={x(yr)} y={H - 4} textAnchor="middle" className="fill-muted-foreground text-[10px]">{yr}</text>
        ))}
        {storms.map((s) => (
          <circle
            key={s.storm_id}
            data-pop
            cx={x(s.year)}
            cy={y(s.min_distance_km)}
            r={CAT_R[s.category] ?? 3}
            fill={s.hurricane_force ? "var(--risk-4)" : "var(--cyan)"}
            fillOpacity={0.85}
            stroke="var(--card)"
            strokeWidth={2}
            {...tip.bind(
              <span>
                <b>{String(s.name).charAt(0) + String(s.name).slice(1).toLowerCase()}</b> {s.year} · {s.category} · {fmt(s.min_distance_km, 0)} km
              </span>,
            )}
          />
        ))}
      </svg>
      <div className="mt-2 flex gap-4 text-xs text-muted-foreground">
        <span className="inline-flex items-center gap-1.5"><span className="size-2 rounded-full bg-[var(--risk-4)]" />Hurricane force</span>
        <span className="inline-flex items-center gap-1.5"><span className="size-2 rounded-full bg-[var(--cyan)]" />Tropical-storm force</span>
        <span>· size = category · height = closest distance (km)</span>
      </div>
      {tip.node}
    </CardFrame>
  );
}

function SharedStormsCard({ data }: { data: Any }) {
  const lang = useStore((s) => s.lang);
  const name = useHubName();
  const t = dict[lang];
  return (
    <CardFrame title={t.sharedStorms} subtitle={`≤ ${data.radius_km} km · ${data.since_year}–`} actions={<MapButton ids={data.hubs.map((h: Any) => h.hub_id)} />}>
      <ul className="flex flex-col gap-4">
        {data.pairs.map((p: Any) => (
          <li key={p.hubs.join("-")}>
            <div className="flex items-baseline justify-between gap-3">
              <span className="text-[15px] font-medium">{name(p.hubs[0])} ↔ {name(p.hubs[1])}</span>
              <span className="num text-sm text-muted-foreground">
                {p.shared_hurricane_force} / {p.share_denominator ?? "–"}
              </span>
            </div>
            <div className="mt-2">
              <Bar value={p.share_pct ?? null} color="var(--risk-3)" />
            </div>
            {p.shared_storms?.length > 0 && (
              <p className="mt-2 text-xs text-muted-foreground">
                {p.shared_storms
                  .filter((s: Any) => s.hurricane_force_at_both)
                  .map((s: Any) => `${String(s.name).charAt(0)}${String(s.name).slice(1).toLowerCase()} ${s.year}`)
                  .join(" · ") || "—"}
              </p>
            )}
          </li>
        ))}
      </ul>
    </CardFrame>
  );
}

export { bandOf };
