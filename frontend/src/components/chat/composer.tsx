"use client";

import { useEffect, useRef, useState } from "react";
import { ArrowUpIcon, LoaderIcon, MicIcon, SquareIcon } from "lucide-react";
import { useStore } from "@/lib/store";
import { dict } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { startRecording, VoiceError, type Recording } from "@/lib/voice";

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

  // ---- voice: record → transcribe → the text lands in the box, editable before sending (D-23)
  const [mic, setMic] = useState<"idle" | "starting" | "recording" | "transcribing">("idle");
  const [voiceErr, setVoiceErr] = useState<string | null>(null);
  const rec = useRef<Recording | null>(null);
  const meter = useRef<HTMLSpanElement>(null);
  useEffect(() => () => rec.current?.cancel(), []);
  useEffect(() => {
    if (mic !== "recording") return;
    let raf = 0;
    const tick = () => {
      const l = rec.current?.level() ?? 0;
      if (meter.current) meter.current.style.transform = `scale(${1 + l * 0.9})`;
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [mic]);

  const finishRecording = async () => {
    const r = rec.current;
    if (!r) return;
    rec.current = null;
    setMic("transcribing");
    try {
      const text = await r.finish();
      setValue((v) => (v.trim() ? `${v.trim()} ${text}` : text));
      ref.current?.focus();
    } catch (e) {
      setVoiceErr(t.voiceErr[e instanceof VoiceError ? e.code : "service"]);
    } finally {
      setMic("idle");
    }
  };
  const toggleMic = async () => {
    if (mic === "recording") return void finishRecording();
    if (mic !== "idle") return;
    setVoiceErr(null);
    setMic("starting");
    try {
      rec.current = await startRecording(lang, () => void finishRecording());
      setMic("recording");
    } catch (e) {
      setMic("idle");
      setVoiceErr(t.voiceErr[e instanceof VoiceError ? e.code : "service"]);
    }
  };

  const submit = () => {
    if (!value.trim() || busy) return;
    void ask(value);
    setValue("");
  };

  return (
    <form
      data-tour="composer"
      onSubmit={(e) => {
        e.preventDefault();
        submit();
      }}
      className={cn(
        "group relative rounded-[26px] p-px transition-shadow",
        busy ? "agent-light [--spin:0deg] animate-[spin-border_3s_linear_infinite]" : "bg-border focus-within:bg-[color-mix(in_oklab,var(--iris)_55%,var(--border))]",
      )}
    >
      <div className="flex items-end gap-1.5 rounded-[25px] bg-raised py-2 pe-2 ps-5 shadow-[var(--shadow-card)]">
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
            "max-h-56 flex-1 resize-none bg-transparent py-2 leading-relaxed outline-none placeholder:text-muted-foreground/80 focus-visible:outline-none",
            large ? "text-[17px]" : "text-[16px]",
          )}
        />
        {!busy && (
          <button
            type="button"
            onClick={() => void toggleMic()}
            aria-label={mic === "recording" ? t.stopRecording : mic === "transcribing" ? t.transcribing : t.speak}
            aria-pressed={mic === "recording"}
            title={mic === "recording" ? t.stopRecording : t.speak}
            disabled={mic === "transcribing" || mic === "starting"}
            className={cn(
              "relative grid size-10 shrink-0 place-items-center rounded-full transition-colors",
              mic === "recording" ? "text-white" : "text-muted-foreground hover:bg-muted hover:text-foreground",
            )}
          >
            {mic === "recording" && (
              <span ref={meter} aria-hidden className="agent-light absolute inset-0 rounded-full transition-transform duration-75" />
            )}
            <span className="relative">
              {mic === "transcribing" || mic === "starting" ? (
                <LoaderIcon className="size-[18px] animate-spin" />
              ) : mic === "recording" ? (
                <SquareIcon className="size-3.5 fill-current" />
              ) : (
                <MicIcon className="size-[18px]" />
              )}
            </span>
          </button>
        )}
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
            className="grid size-10 shrink-0 place-items-center rounded-full bg-primary text-primary-foreground shadow-[var(--shadow-button)] transition-all hover:opacity-90 active:scale-95 disabled:bg-secondary disabled:text-muted-foreground disabled:shadow-none"
          >
            <ArrowUpIcon className="size-[18px]" />
          </button>
        )}
      </div>
      {voiceErr && (
        <p role="status" className="absolute inset-x-5 -top-7 truncate text-xs text-[var(--warn)]">
          {voiceErr}
        </p>
      )}
    </form>
  );
}
