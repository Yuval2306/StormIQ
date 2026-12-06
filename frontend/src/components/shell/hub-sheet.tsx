"use client";

import { useEffect, useState } from "react";
import { MapPinIcon, MessageSquareIcon, TriangleAlertIcon } from "lucide-react";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { useStore } from "@/lib/store";
import { BAND_NAME, dict, hazardName, LEVEL_NAME } from "@/lib/i18n";
import { bandVar, fmt, levelVar } from "@/lib/risk";
import { HAZARDS, type Contribution, type HubStrategic, type Level, type Units } from "@/lib/types";
import { cn } from "@/lib/utils";

/** Unit display for raw indicator values (deterministic UI formatting, the same conversions the agent's tools use). */
function display(c: Contribution, units: Units) {
  if (c.raw == null) return "–";
  if (units === "metric" && c.unit === "in") return `${fmt(c.raw * 25.4, 0)} mm`;
  if (units === "metric" && c.unit === "in/yr") return `${fmt(c.raw * 2.54, 0)} cm/yr`;
  return `${fmt(c.raw, c.raw < 10 ? 1 : 0)} ${c.unit}`;
}

const STATUS_TONE: Record<string, string> = {
  ok: "",
  partial: "text-[var(--warn)]",
  inferred: "text-[var(--warn)]",
  missing: "text-[var(--destructive)]",
  not_applicable: "text-muted-foreground",
};

export function HubSheet() {
  const { openHub, setOpenHub, lang, units, operational, ask, showTracks } = useStore();
  const [loaded, setLoaded] = useState<HubStrategic | null>(null);
  const data = loaded && loaded.hub.id === openHub ? loaded : null; // never show the previous hub's numbers
  const t = dict[lang];

  useEffect(() => {
    if (!openHub) return;
    let live = true;
    api.hub(openHub).then((r) => live && setLoaded(r.hubs[0] ?? null)).catch(() => {});
    return () => {
      live = false;
    };
  }, [openHub]);

  const op = openHub ? operational?.hubs[openHub] : undefined;
  const name = data ? (lang === "he" ? data.hub.name_he : data.hub.name_en) : "";

  return (
    <Sheet open={!!openHub} onOpenChange={(o) => !o && setOpenHub(null)}>
      <SheetContent side={lang === "he" ? "left" : "right"} className="w-full gap-0 overflow-y-auto p-0 sm:max-w-[30rem]">
        <SheetHeader className="sticky top-0 z-10 border-b bg-background/85 px-6 py-5 backdrop-blur-xl">
          <SheetTitle className="text-2xl font-semibold tracking-[-0.03em]">{name || "…"}</SheetTitle>
          <SheetDescription>
            {data ? `${data.hub.county} County, ${data.hub.state}${data.hub.is_port ? " · port" : ""}` : ""}
          </SheetDescription>
        </SheetHeader>
        {data && (
          <div className="flex flex-col gap-6 px-6 py-6">
            <section className="flex flex-wrap items-end gap-x-8 gap-y-3">
              <div>
                <div className="text-xs text-muted-foreground">{t.overall}</div>
                <div className="num text-[56px] font-semibold leading-none tracking-[-0.045em]">{fmt(data.composite)}</div>
              </div>
              <div className="flex flex-col gap-1 pb-1.5 text-[13px] text-muted-foreground">
                {data.composite_band && (
                  <span className="inline-flex items-center gap-1.5">
                    <span className="size-2 rounded-full" style={{ background: bandVar(data.composite_band) }} />
                    {BAND_NAME[data.composite_band][lang]}
                  </span>
                )}
                <span className="num">
                  {t.rank} {data.rank} {t.of} 40
                  {data.rank_p5_p95 && ` (${data.rank_p5_p95[0]}–${data.rank_p5_p95[1]})`}
                </span>
                {data.composite_range && (
                  <span className="num">
                    {t.range} {fmt(data.composite_range[0])}–{fmt(data.composite_range[1])}
                  </span>
                )}
              </div>
            </section>

            {data.peak_masked && data.peak_hazard && (
              <p className="flex items-start gap-2 rounded-2xl bg-[color-mix(in_oklab,var(--warn)_12%,transparent)] px-4 py-3 text-sm">
                <TriangleAlertIcon className="mt-0.5 size-4 shrink-0 text-[var(--warn)]" />
                {t.peakHidden(hazardName(data.peak_hazard, lang), fmt(data.peak_score))}
              </p>
            )}

            <section className="rounded-2xl border px-4 py-3">
              <div className="flex items-center justify-between text-sm">
                <span className="text-muted-foreground">{t.operationalNow}</span>
                <span className="font-medium" style={{ color: levelVar((op?.level ?? "normal") as Level) }}>
                  {LEVEL_NAME[(op?.level ?? "normal") as Level][lang]}
                </span>
              </div>
              {op?.alerts?.length ? (
                <ul className="mt-2 flex flex-col gap-1 text-[13px]">
                  {op.alerts.map((a) => (
                    <li key={a.id} className="flex justify-between gap-3">
                      <span>{a.event}</span>
                      <span className="text-muted-foreground">{a.matched_on === "county" ? "county-wide" : "zone"}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-1 text-[13px] text-muted-foreground">{t.noActiveAlerts}</p>
              )}
            </section>

            <section className="flex flex-col gap-5">
              <h3 className="text-sm font-semibold">{t.inputs}</h3>
              {HAZARDS.map((hz) => {
                const h = data.hazards[hz];
                return (
                  <div key={hz} className="flex flex-col gap-2.5">
                    <div className="flex items-baseline justify-between gap-3">
                      <span className="text-[15px] font-medium">{hazardName(hz, lang)}</span>
                      <span className="flex items-baseline gap-2 text-xs text-muted-foreground">
                        {h.confidence !== "high" && <span>{t.confidence}: {h.confidence}</span>}
                        <span className="num text-lg font-semibold text-foreground">{fmt(h.score)}</span>
                      </span>
                    </div>
                    <div className="h-2 rounded-full bg-muted">
                      <div className="h-full rounded-full" style={{ width: `${Math.max(h.score ?? 0, 1.5)}%`, background: bandVar(h.band) }} />
                    </div>
                    <ul className="flex flex-col gap-1.5">
                      {(h.contributions ?? []).map((c) => (
                        <li key={c.key} className="grid grid-cols-[minmax(0,1fr)_auto] items-baseline gap-x-3 text-[13px]">
                          <span className="truncate text-muted-foreground" title={c.source}>
                            {lang === "he" ? c.label_he : c.label_en}
                          </span>
                          <span className={cn("num", STATUS_TONE[c.status])}>
                            {c.status === "not_applicable" ? "n/a" : display(c, units)}
                            <span className="ms-2 text-muted-foreground">{fmt(c.sub_score, 0)}</span>
                          </span>
                        </li>
                      ))}
                    </ul>
                    {h.caveats.length > 0 && (
                      <p className="text-xs text-[var(--warn)]">{h.caveats.join(" · ").toLowerCase().replaceAll("_", " ")}</p>
                    )}
                    {hz === "HUR" && (h.score ?? 0) > 0 && (
                      <div className="flex gap-2">
                        <Button variant="outline" size="sm" onClick={() => void showTracks(data.hub.id)}>
                          <MapPinIcon data-icon="inline-start" />
                          {t.stormHistory}
                        </Button>
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => {
                            setOpenHub(null);
                            void ask(lang === "he" ? `אילו סופות עומדות מאחורי ציון ההוריקן של ${name}?` : `Which storms are behind ${name}'s hurricane score?`);
                          }}
                        >
                          <MessageSquareIcon data-icon="inline-start" />
                          {t.ask}
                        </Button>
                      </div>
                    )}
                  </div>
                );
              })}
            </section>
            <p className="text-xs text-muted-foreground">{t.scale}</p>
          </div>
        )}
      </SheetContent>
    </Sheet>
  );
}
