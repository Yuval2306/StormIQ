"use client";

import { PauseIcon, PlayIcon } from "lucide-react";
import { useStore } from "@/lib/store";
import { BAND_NAME, dict, hazardName, LEVEL_NAME } from "@/lib/i18n";
import { BANDS, LEVELS } from "@/lib/risk";
import { HAZARDS, type HazardOrAll } from "@/lib/types";
import { cn } from "@/lib/utils";
import { RADAR_FRAMES } from "./map-style";

function Seg<T extends string>(props: {
  label: string;
  value: T;
  options: { value: T; label: string }[];
  onChange: (v: T) => void;
}) {
  return (
    <div role="radiogroup" aria-label={props.label} className="glass flex rounded-full p-1">
      {props.options.map((o) => (
        <button
          key={o.value}
          role="radio"
          aria-checked={props.value === o.value}
          onClick={() => props.onChange(o.value)}
          className={cn(
            "rounded-full px-3.5 py-1.5 text-[13px] font-medium text-muted-foreground transition-colors hover:text-foreground",
            props.value === o.value && "bg-foreground text-background hover:text-background",
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function MapTopControls() {
  const { lang, lens, hazard, layers, setLens, setHazard, toggleLayer } = useStore();
  const t = dict[lang];
  return (
    <div className="pointer-events-none absolute inset-x-4 top-4 z-10 flex items-start justify-between gap-2">
      {/* lens above hazard, layers opposite: fits a half-width map without wrapping into a third row */}
      <div className="pointer-events-auto flex min-w-0 flex-col items-start gap-2">
        <Seg
          label={t.hazard}
          value={lens}
          onChange={setLens}
          options={[
            { value: "strategic", label: t.lensStrategicLong },
            { value: "operational", label: t.lensOperationalLong },
          ]}
        />
        {lens === "strategic" && (
          <Seg<HazardOrAll>
            label={t.hazard}
            value={hazard}
            onChange={setHazard}
            options={(["COMPOSITE", ...HAZARDS] as HazardOrAll[]).map((h) => ({ value: h, label: hazardName(h, lang) }))}
          />
        )}
      </div>
      <div className="glass pointer-events-auto flex shrink-0 rounded-full p-1">
        {(["radar", "alerts", "labels"] as const).map((k) => (
          <button
            key={k}
            aria-pressed={layers[k]}
            onClick={() => toggleLayer(k)}
            className={cn(
              "rounded-full px-3 py-1.5 text-[13px] font-medium text-muted-foreground transition-colors hover:text-foreground",
              layers[k] && "text-foreground bg-secondary",
            )}
          >
            {t[k]}
          </button>
        ))}
      </div>
    </div>
  );
}

export function MapBottomControls() {
  const { lang, lens, layers, radarFrame, radarPlaying, setRadar } = useStore();
  const t = dict[lang];
  const ramp = lens === "operational" ? LEVELS : BANDS;
  return (
    <div className="pointer-events-none absolute inset-x-4 bottom-4 z-10 flex flex-wrap items-end justify-between gap-3">
      <div className="glass pointer-events-auto flex flex-col gap-2 rounded-2xl px-4 py-3">
        <span className="text-xs text-muted-foreground">
          {lens === "operational" ? t.lensOperationalLong : t.overall}
        </span>
        <div className="flex gap-0.5">
          {ramp.map((b, i) => (
            <span
              key={b}
              className="h-1.5 w-10 first:rounded-s-full last:rounded-e-full"
              style={{
                background:
                  lens === "operational"
                    ? ["var(--faint)", "var(--warn)", "var(--risk-4)", "var(--destructive)"][i]
                    : `var(--risk-${i + 1})`,
              }}
            />
          ))}
        </div>
        <div className="flex justify-between gap-4 text-[11px] text-muted-foreground">
          <span>{lens === "operational" ? LEVEL_NAME.normal[lang] : BAND_NAME.very_low[lang]}</span>
          <span>{lens === "operational" ? LEVEL_NAME.critical[lang] : BAND_NAME.very_high[lang]}</span>
        </div>
      </div>

      {layers.radar && (
        <div className="glass pointer-events-auto flex min-w-[min(420px,100%)] items-center gap-3 rounded-2xl py-2 ps-2 pe-4">
          <button
            onClick={() => setRadar({ playing: !radarPlaying })}
            aria-label={radarPlaying ? t.pause : t.play}
            className="grid size-9 place-items-center rounded-full bg-foreground text-background transition-transform active:scale-95"
          >
            {radarPlaying ? <PauseIcon className="size-4" /> : <PlayIcon className="size-4 translate-x-px" />}
          </button>
          <div className="flex flex-1 flex-col gap-1.5">
            <div className="flex justify-between text-[11px] text-muted-foreground">
              <span>{t.radar}</span>
              <span className="num text-foreground">{t.radarAgo(RADAR_FRAMES[radarFrame])}</span>
            </div>
            <input
              type="range"
              min={0}
              max={RADAR_FRAMES.length - 1}
              value={radarFrame}
              aria-label={t.radar}
              onChange={(e) => setRadar({ frame: Number(e.target.value), playing: false })}
              className="h-1 w-full cursor-pointer accent-[var(--cyan)]"
              dir="ltr"
            />
          </div>
        </div>
      )}
    </div>
  );
}
