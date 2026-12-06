"use client";

import { useEffect, useRef, useState } from "react";
import { ArrowUpIcon, SquareIcon } from "lucide-react";
import { useStore } from "@/lib/store";
import { dict } from "@/lib/i18n";
import { cn } from "@/lib/utils";

export function Composer({ large = false }: { large?: boolean }) {
  const lang = useStore((s) => s.lang);
  const busy = useStore((s) => s.busy);
  const ask = useStore((s) => s.ask);
  const stop = useStore((s) => s.stop);
  const hasTurns = useStore((s) => s.turns.length > 0);
  const [value, setValue] = useState("");
  const ref = useRef<HTMLTextAreaElement>(null);
  const t = dict[lang];

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 220)}px`;
  }, [value]);

  // "/" focuses the composer from anywhere, like a search field.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "/" && document.activeElement?.tagName !== "TEXTAREA" && document.activeElement?.tagName !== "INPUT") {
        e.preventDefault();
        ref.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const submit = () => {
    if (!value.trim() || busy) return;
    void ask(value);
    setValue("");
  };

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        submit();
      }}
      className={cn(
        "group relative rounded-[26px] p-px transition-shadow",
        busy ? "agent-light [--spin:0deg] animate-[spin-border_3s_linear_infinite]" : "bg-border focus-within:bg-[color-mix(in_oklab,var(--iris)_55%,var(--border))]",
      )}
    >
      <div className="flex items-end gap-2 rounded-[25px] bg-card ps-5 pe-2.5 py-2.5 shadow-[var(--shadow-float)]">
        <label htmlFor="ask" className="sr-only">
          {t.ask}
        </label>
        <textarea
          id="ask"
          ref={ref}
          rows={1}
          dir="auto"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              submit();
            }
          }}
          placeholder={hasTurns ? t.askFollowUp : t.askPlaceholder}
          className={cn(
            "max-h-56 flex-1 resize-none bg-transparent py-2 leading-relaxed outline-none placeholder:text-muted-foreground",
            large ? "text-[17px]" : "text-[16px]",
          )}
        />
        {busy ? (
          <button
            type="button"
            onClick={stop}
            aria-label={t.stop}
            className="grid size-10 shrink-0 place-items-center rounded-full bg-foreground text-background transition-transform active:scale-95"
          >
            <SquareIcon className="size-3.5 fill-current" />
          </button>
        ) : (
          <button
            type="submit"
            aria-label={t.send}
            disabled={!value.trim()}
            className="grid size-10 shrink-0 place-items-center rounded-full bg-primary text-primary-foreground transition-all active:scale-95 disabled:bg-muted disabled:text-muted-foreground"
          >
            <ArrowUpIcon className="size-[18px]" />
          </button>
        )}
      </div>
    </form>
  );
}
