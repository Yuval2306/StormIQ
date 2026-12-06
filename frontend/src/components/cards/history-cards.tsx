"use client";

import { ExternalLinkIcon } from "lucide-react";
import { dict } from "@/lib/i18n";
import { useStore } from "@/lib/store";
import type { Lang } from "@/lib/types";
import { CardFrame, useHoverTip, useHubName } from "./card-frame";

/* eslint-disable @typescript-eslint/no-explicit-any */
type Any = any;

const AGG_LABEL: Record<string, Record<Lang, string>> = {
  total_precip_in: { en: "Precipitation", he: "משקעים" },
  total_snow_in: { en: "Snowfall", he: "שלג" },
  max_tmax_f: { en: "Hottest day", he: "היום החם ביותר" },
  min_tmin_f: { en: "Coldest night", he: "הלילה הקר ביותר" },
};

/** "2019" → "’19" so a long run of years fits under the bars; other labels unchanged. */
const shortPeriod = (p: string) => (/^\d{4}$/.test(p) ? `’${p.slice(2)}` : p);
const titleCase = (s: string) => s.toLowerCase().replace(/\b\w/g, (c) => c.toUpperCase());
/** "new snowfall >= 0.1 in" → "New snowfall ≥ 0.1 in" (display only). */
const condLabel = (s: string) => {
  const t = String(s).replace(/>=/g, "≥").replace(/<=/g, "≤");
  return t.charAt(0).toUpperCase() + t.slice(1);
};

/** An aggregate as shown in the user's units (metric strings are precomputed by the backend). */
function aggText(key: string, v: Any, metric: Record<string, string> | undefined, units: string): string | null {
  if (v == null) return null;
  if (units === "metric" && metric?.[key]) return metric[key];
  const n = typeof v === "object" ? v.value : v;
  return key.endsWith("_f") ? `${n} °F` : `${n} in`;
}

export function WeatherHistoryCard({ data }: { data: Any }) {
  const lang = useStore((s) => s.lang);
  const units = useStore((s) => s.units);
  const name = useHubName();
  const tip = useHoverTip();
  const t = dict[lang];
  const periods: Any[] = data.periods ?? [];
  const station = (data.stations ?? [])[0];
  const subtitle = [
    `${data.start} – ${data.end}`,
    data.data_through && t.dataThrough(data.data_through),
    station && `${t.station}: ${titleCase(String(station.station_name).split(",")[0])} (${station.distance_km} km)`,
  ]
    .filter(Boolean)
    .join(" · ");

  return (
    <CardFrame
      title={`${t.weatherHistory}: ${name(data.hub?.hub_id, data.hub?.name)}`}
      subtitle={subtitle}
      footer={data.caveats?.length ? data.caveats.join(" ") : undefined}
    >
      {periods.length === 1 ? (
        <SinglePeriod p={periods[0]} units={units} lang={lang} />
      ) : (
        <PeriodBars periods={periods} units={units} lang={lang} tip={tip} />
      )}
      {tip.node}
    </CardFrame>
  );
}

function SinglePeriod({ p, units, lang }: { p: Any; units: string; lang: Lang }) {
  const t = dict[lang];
  return (
    <div className="flex flex-col gap-4">
      {(p.conditions ?? []).filter((c: Any) => c.available !== false).map((c: Any) => (
        <div key={c.label} className="flex flex-col gap-1.5">
          <div className="flex items-baseline justify-between gap-3">
            <span className="text-[14px] font-medium" dir="auto">{condLabel(c.label)}</span>
            <span className="num text-sm">
              <b className="text-[17px]">{c.days_met}</b> {t.daysMet}
              {c.pct_of_days_with_data != null && (
                <span className="text-muted-foreground"> · {c.pct_of_days_with_data}% {t.ofDaysWithData}</span>
              )}
            </span>
          </div>
          <div className="relative h-2 w-full rounded-full bg-muted">
            <div data-grow className="absolute inset-y-0 start-0 rounded-full bg-[var(--iris)]" style={{ width: `${c.pct_of_days_with_data ?? 0}%` }} />
            {c.normal && (
              <span
                className="absolute -inset-y-1 w-0.5 rounded-full bg-foreground/70"
                style={{ insetInlineStart: `${c.normal.pct_avg}%` }}
                title={`${t.normal}: ${c.normal.pct_avg}%`}
              />
            )}
          </div>
          {c.normal && (
            <span className="text-xs text-muted-foreground">
              {t.normal} (1995–2024): {c.normal.days_met_avg} {t.daysMet} · {c.normal.pct_avg}%
            </span>
          )}
        </div>
      ))}
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {Object.keys(AGG_LABEL).map((k) => {
          const v = p.aggregates?.[k];
          const text = aggText(k, v, p.metric_display, units);
          if (!text) return null;
          return (
            <div key={k} className="rounded-2xl border border-[var(--hairline)] bg-muted/40 px-3 py-2.5">
              <dt className="text-xs text-muted-foreground">{AGG_LABEL[k][lang]}</dt>
              <dd className="num text-[15px] font-medium">{text}</dd>
              {typeof v === "object" && v?.date && <dd className="text-[11px] text-muted-foreground">{v.date}</dd>}
            </div>
          );
        })}
      </dl>
    </div>
  );
}

/** One bar per period: the share of days meeting the first condition, or total precipitation without one. */
function PeriodBars({ periods, units, lang, tip }: { periods: Any[]; units: string; lang: Lang; tip: ReturnType<typeof useHoverTip> }) {
  const t = dict[lang];
  const cond = periods[0]?.conditions?.[0];
  const value = (p: Any): number | null =>
    cond ? (p.conditions?.[0]?.pct_of_days_with_data ?? null) : (p.aggregates?.total_precip_in ?? null);
  const label = (p: Any) =>
    cond
      ? `${p.conditions[0].days_met} ${t.daysMet} · ${p.conditions[0].pct_of_days_with_data ?? "–"}%`
      : aggText("total_precip_in", p.aggregates?.total_precip_in, p.metric_display, units) ?? "–";
  const normal = (p: Any): number | null => (cond ? (p.conditions?.[0]?.normal?.pct_avg ?? null) : null);
  // Scale to the data (not 0–100): a 15% share should fill the chart, not sit at its floor.
  const max = Math.max(1e-9, ...periods.map((p) => Math.max(value(p) ?? 0, normal(p) ?? 0))) * 1.15;
  const W = 400, H = 140, x0 = 4, x1 = 396, base = H - 20;
  const bw = (x1 - x0) / Math.max(periods.length, 1);
  return (
    <div className="flex flex-col gap-2">
      <span className="text-[13px] text-muted-foreground" dir="auto">
        {cond ? `${condLabel(cond.label)} (% ${t.ofDaysWithData})` : AGG_LABEL.total_precip_in[lang]}
      </span>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={cond?.label ?? "Precipitation by period"}>
        <line x1={x0} x2={x1} y1={base} y2={base} stroke="var(--border)" />
        {periods.map((p, i) => {
          const v = value(p);
          const h = v == null ? 0 : (v / max) * (base - 10);
          const x = x0 + i * bw + Math.min(2, bw * 0.1);
          const w = Math.max(2, bw - Math.min(4, bw * 0.2));
          return (
            <g key={p.label} {...tip.bind(<span><b>{p.label}</b> · {label(p)}</span>)}>
              <rect x={x0 + i * bw} y={0} width={bw} height={H} fill="transparent" />
              <rect x={x} y={base - h} width={w} height={Math.max(h, v == null ? 0 : 1)} rx={Math.min(4, w / 2)} fill="var(--iris)" />
              {normal(p) != null && (
                <line x1={x - 1} x2={x + w + 1} y1={base - (normal(p)! / max) * (base - 10)} y2={base - (normal(p)! / max) * (base - 10)}
                      stroke="var(--foreground)" strokeOpacity={0.7} strokeWidth={2} strokeDasharray="3 2" />
              )}
              {periods.length <= 12 && v != null && (
                <text x={x + w / 2} y={base - h - 4} textAnchor="middle" className="fill-foreground text-[10px]">
                  {cond ? `${v}%` : v}
                </text>
              )}
              {(periods.length <= 12 || i % Math.ceil(periods.length / 10) === 0) && (
                <text x={x + w / 2} y={H - 6} textAnchor="middle" className="fill-muted-foreground text-[9px]">
                  {p.label.length > 7 ? p.label.slice(2) : p.label}
                </text>
              )}
            </g>
          );
        })}
      </svg>
      {periods.some((p) => normal(p) != null) && (
        <span className="inline-flex items-center gap-2 text-xs text-muted-foreground">
          <svg width="16" height="4" aria-hidden><line x1="0" x2="16" y1="2" y2="2" stroke="currentColor" strokeWidth="2" strokeDasharray="3 2" /></svg>
          {t.normal} (1995–2024)
        </span>
      )}
    </div>
  );
}

export function AlertHistoryCard({ data }: { data: Any }) {
  const lang = useStore((s) => s.lang);
  const name = useHubName();
  const tip = useHoverTip();
  const t = dict[lang];
  const types: Any[] = (data.by_type ?? []).slice(0, 8);
  const max = Math.max(1, ...types.map((x) => x.count));
  const periods: Any[] = data.by_period ?? [];
  const pmax = Math.max(1, ...periods.map((p) => p.count));
  return (
    <CardFrame
      title={`${t.alertHistory}: ${name(data.hub_id, data.hub_name)}`}
      subtitle={`${data.period?.start} – ${data.period?.end} · ${data.total_products} ${t.products} · ${data.days_with_any_in_effect} ${t.daysInEffect}`}
    >
      <ul className="flex flex-col gap-2.5">
        {types.map((x) => (
          <li key={x.type} className="flex flex-col gap-1">
            <div className="flex items-baseline justify-between gap-3 text-[13px]">
              <span>{x.type}</span>
              <span className="num text-muted-foreground">
                <b className="text-foreground">{x.count}</b> · {x.days_in_effect} {t.daysInEffect}
              </span>
            </div>
            <div className="h-1.5 w-full rounded-full bg-muted">
              <div data-grow className="h-full rounded-full bg-[var(--warn)]" style={{ width: `${(x.count / max) * 100}%` }} />
            </div>
          </li>
        ))}
      </ul>
      {periods.length > 1 && (
        <div className="mt-4 flex flex-col gap-1">
          <div className="flex h-16 items-end gap-[2px]" role="img" aria-label="Products per period">
            {periods.map((p) => (
              <div
                key={p.period}
                className="flex-1 rounded-t-[3px] bg-[var(--warn)]/70 hover:bg-[var(--warn)]"
                style={{ height: `${Math.max(4, (p.count / pmax) * 100)}%` }}
                {...tip.bind(<span><b>{p.period}</b> · {p.count} {t.products}</span>)}
              />
            ))}
          </div>
          <div className="flex gap-[2px] text-[10px] text-muted-foreground">
            {periods.map((p, i) => (
              <span key={p.period} className="flex-1 truncate text-center">
                {periods.length <= 12 || i % Math.ceil(periods.length / 8) === 0 ? shortPeriod(p.period) : ""}
              </span>
            ))}
          </div>
        </div>
      )}
      {data.events?.length > 0 && (
        <div className="mt-4 flex flex-col gap-1 text-xs">
          <span className="text-muted-foreground">{t.recent}</span>
          {data.events.slice(0, 4).map((e: Any) => (
            <a key={e.link ?? e.start_local} href={e.link ?? undefined} target="_blank" rel="noreferrer" className="inline-flex w-fit items-center gap-1 hover:underline">
              {e.type} · {e.start_local.slice(0, 10)}
              {e.link && <ExternalLinkIcon className="size-3 opacity-60" />}
            </a>
          ))}
        </div>
      )}
      {tip.node}
    </CardFrame>
  );
}
