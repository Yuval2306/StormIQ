"use client";

import { BellIcon, MoonIcon, PlusIcon, SlidersHorizontalIcon, SunIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { useStore } from "@/lib/store";
import { BAND_NAME, dict, hazardName, LEVEL_NAME } from "@/lib/i18n";
import { levelIndex, levelVar } from "@/lib/risk";
import type { Band, HazardOrAll, Level, Notification } from "@/lib/types";
import { AgentOrb } from "@/components/chat/agent-orb";
import { WeightsPanel } from "./weights-panel";

function IconTip({ label, children }: { label: string; children: React.ReactElement }) {
  return (
    <Tooltip>
      <TooltipTrigger render={children} />
      <TooltipContent>{label}</TooltipContent>
    </Tooltip>
  );
}

function AlertsPopover() {
  const { lang, operational, notifications, unread, markAllRead, setOpenHub, strategic } = useStore();
  const t = dict[lang];
  const name = (id: string) => {
    const h = strategic?.hubs.find((x) => x.hub.id === id)?.hub;
    return h ? (lang === "he" ? h.name_he : h.name_en) : id;
  };
  const active = Object.entries(operational?.hubs ?? {})
    .filter(([, v]) => levelIndex(v.level) >= 1)
    .sort((a, b) => b[1].score - a[1].score);
  return (
    <Popover onOpenChange={(o) => !o && void markAllRead()}>
      <IconTip label={t.notifications}>
        <PopoverTrigger
          render={
            <Button variant="ghost" size="icon" aria-label={t.notifications} className="relative">
              <BellIcon />
              {unread > 0 && (
                <span className="absolute end-1.5 top-1.5 size-2 rounded-full bg-[var(--destructive)] ring-2 ring-background" />
              )}
            </Button>
          }
        />
      </IconTip>
      <PopoverContent align="end" className="w-[22rem] gap-0 p-0">
        <div className="border-b px-4 py-3">
          <div className="text-sm font-semibold">{t.lensOperationalLong}</div>
          <div className="text-xs text-muted-foreground">NWS · api.weather.gov</div>
        </div>
        <ul className="max-h-72 overflow-y-auto py-1">
          {active.length === 0 && <li className="px-4 py-3 text-sm text-muted-foreground">{t.allClear}</li>}
          {active.map(([id, v]) => (
            <li key={id}>
              <button
                onClick={() => setOpenHub(id)}
                className="flex w-full items-center justify-between gap-3 px-4 py-2 text-start text-sm hover:bg-muted"
              >
                <span className="font-medium">{name(id)}</span>
                <span className="inline-flex items-center gap-1.5 text-xs" style={{ color: levelVar(v.level as Level) }}>
                  <span className="size-1.5 rounded-full" style={{ background: levelVar(v.level as Level) }} />
                  {LEVEL_NAME[v.level as Level][lang]}
                </span>
              </button>
            </li>
          ))}
        </ul>
        <div className="border-t px-4 py-3">
          <div className="mb-2 text-xs font-medium text-muted-foreground">{t.notifications}</div>
          {notifications.length === 0 ? (
            <p className="text-xs text-muted-foreground">{t.noNotifications}</p>
          ) : (
            <ul className="flex max-h-40 flex-col gap-1.5 overflow-y-auto text-xs">
              {notifications.slice(0, 12).map((n) => (
                <li key={n.id} className={n.read ? "text-muted-foreground" : ""}>
                  <span className="font-medium">{name(n.hub_id)}</span>{" "}
                  {describe(n, lang)}
                  <span className="text-muted-foreground">
                    {" · "}
                    {new Intl.DateTimeFormat(lang === "he" ? "he-IL" : "en-US", { dateStyle: "short", timeStyle: "short" }).format(new Date(n.created_at))}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </PopoverContent>
    </Popover>
  );
}

/** "Hurricane (long-term): Low → Moderate" for band changes; "Normal → High" for operational levels. */
function describe(n: Notification, lang: "en" | "he"): string {
  if (n.kind === "strategic_band") {
    const d = (n.detail ?? {}) as { hazard?: string };
    const hz = d.hazard && d.hazard in BAND_HAZARDS ? hazardName(d.hazard as HazardOrAll, lang) : (d.hazard ?? "");
    const b = (x: string | null) => (x ? (BAND_NAME[x as Band]?.[lang] ?? x) : "–");
    return `${hz} (${dict[lang].longTerm}): ${b(n.from_level)} → ${b(n.to_level)}`;
  }
  const l = (x: string | null) => (x ? (LEVEL_NAME[x as Level]?.[lang] ?? x) : "–");
  return `${l(n.from_level)} → ${l(n.to_level)}`;
}
const BAND_HAZARDS = { COMPOSITE: 1, HUR: 1, FLD: 1, WIN: 1, HEAT: 1, COLD: 1 };

export function Header() {
  const { lang, theme, units, setLang, setTheme, setUnits, newChat, turns, busy } = useStore();
  const t = dict[lang];
  return (
    <header className="flex h-16 shrink-0 items-center justify-between gap-2 px-4 sm:px-6">
      <div className="flex items-center gap-2.5">
        <AgentOrb size={28} active={busy} />
        <span className="text-[17px] font-semibold tracking-[-0.02em]">StormIQ</span>
      </div>
      <div className="flex items-center gap-0.5">
        {turns.length > 0 && (
          <Button variant="ghost" size="sm" onClick={newChat} className="me-1">
            <PlusIcon data-icon="inline-start" />
            <span className="hidden sm:inline">{t.newChat}</span>
          </Button>
        )}
        <Popover>
          <IconTip label={t.weights}>
            <PopoverTrigger
              render={
                <Button variant="ghost" size="icon" aria-label={t.weights}>
                  <SlidersHorizontalIcon />
                </Button>
              }
            />
          </IconTip>
          <PopoverContent align="end" className="w-[22rem]">
            <WeightsPanel />
          </PopoverContent>
        </Popover>
        <AlertsPopover />
        <IconTip label={t.unitsLabel}>
          <Button variant="ghost" size="sm" className="num px-2 text-xs" onClick={() => setUnits(units === "imperial" ? "metric" : "imperial")}>
            {t.units[units]}
          </Button>
        </IconTip>
        <IconTip label={t.languageLabel}>
          <Button variant="ghost" size="sm" className="px-2 text-xs" onClick={() => setLang(lang === "en" ? "he" : "en")}>
            {t.language}
          </Button>
        </IconTip>
        <IconTip label={t.theme}>
          <Button variant="ghost" size="icon" aria-label={t.theme} onClick={() => setTheme(theme === "dark" ? "light" : "dark")}>
            {theme === "dark" ? <SunIcon /> : <MoonIcon />}
          </Button>
        </IconTip>
      </div>
    </header>
  );
}
