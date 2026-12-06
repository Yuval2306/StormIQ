"use client";

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import gsap from "gsap";
import { Flip } from "gsap/Flip";
import { Slider } from "@/components/ui/slider";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { Button } from "@/components/ui/button";
import { useStore } from "@/lib/store";
import { dict, hazardName } from "@/lib/i18n";
import { bandVar, fmt } from "@/lib/risk";
import { HAZARDS, type Hazard, type Preset } from "@/lib/types";

gsap.registerPlugin(Flip);

const PRESETS: Preset[] = ["default", "equal", "asset_protection", "continuity"];

/** Feature C, by hand: change the weights and watch the ranking re-order (FLIP-animated). */
export function WeightsPanel() {
  const { lang, preset, customWeights, strategic, setPreset, setCustomWeights } = useStore();
  const t = dict[lang];
  const current = (strategic?.weights ?? {}) as Record<Hazard, number>;
  const [draft, setDraft] = useState<Record<Hazard, number> | null>(null);
  const shown = draft ?? customWeights ?? current;

  // debounce slider moves into one ranking request
  useEffect(() => {
    if (!draft) return;
    const id = setTimeout(() => setCustomWeights(draft), 220);
    return () => clearTimeout(id);
  }, [draft, setCustomWeights]);

  const top = (strategic?.hubs ?? []).slice(0, 8);
  const list = useRef<HTMLOListElement>(null);
  const flipState = useRef<Flip.FlipState | null>(null);
  const order = top.map((h) => h.hub.id).join();
  useLayoutEffect(() => {
    if (flipState.current && list.current) {
      Flip.from(flipState.current, { duration: 0.6, ease: "expo.out", absolute: false, simple: true });
    }
    flipState.current = null;
  }, [order]);
  const capture = () => {
    if (list.current) flipState.current = Flip.getState(list.current.children);
  };

  return (
    <div className="flex flex-col gap-4">
      <div>
        <div className="text-sm font-semibold">{t.weightsTitle}</div>
        <p className="mt-0.5 text-xs text-muted-foreground">{t.weightsHint}</p>
      </div>
      <ToggleGroup
        variant="outline"
        size="sm"
        spacing={1}
        className="flex-wrap"
        value={customWeights ? [] : [preset]}
        onValueChange={(v: string[]) => {
          if (!v[0]) return;
          capture();
          setDraft(null);
          setPreset(v[0] as Preset);
        }}
      >
        {PRESETS.map((p) => (
          <ToggleGroupItem key={p} value={p}>
            {t.presets[p]}
          </ToggleGroupItem>
        ))}
      </ToggleGroup>
      <div className="flex flex-col gap-3">
        {HAZARDS.map((h) => (
          <div key={h} className="grid grid-cols-[4.5rem_minmax(0,1fr)_2.5rem] items-center gap-3">
            <span className="text-[13px]">{hazardName(h, lang)}</span>
            <Slider
              min={0}
              max={60}
              step={1}
              value={[Math.round((shown[h] ?? 0) * 100)]}
              aria-label={hazardName(h, lang)}
              onValueChange={(v: number | readonly number[]) => {
                const n = Array.isArray(v) ? v[0] : (v as number);
                capture();
                setDraft({ ...(shown as Record<Hazard, number>), [h]: n / 100 });
              }}
            />
            <span className="num text-end text-xs text-muted-foreground">{fmt((shown[h] ?? 0) * 100, 0)}</span>
          </div>
        ))}
      </div>
      <ol ref={list} className="flex flex-col gap-1 border-t pt-3">
        {top.map((h) => (
          <li key={h.hub.id} data-flip-id={h.hub.id} className="grid grid-cols-[1.5rem_minmax(0,1fr)_2.5rem] items-center gap-2 text-[13px]">
            <span className="num text-muted-foreground">{h.rank}</span>
            <span className="flex min-w-0 items-center gap-2">
              <span className="size-2 shrink-0 rounded-full" style={{ background: bandVar(h.composite_band) }} />
              <span className="truncate">{lang === "he" ? h.hub.name_he : h.hub.name_en}</span>
            </span>
            <span className="num text-end font-medium">{fmt(h.composite)}</span>
          </li>
        ))}
      </ol>
      {customWeights && (
        <Button variant="ghost" size="sm" className="self-start" onClick={() => { setDraft(null); setPreset("default"); }}>
          {t.reset}
        </Button>
      )}
    </div>
  );
}
