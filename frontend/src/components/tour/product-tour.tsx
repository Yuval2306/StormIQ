"use client";

import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { create } from "zustand";
import { ArrowLeftIcon, ArrowRightIcon, PauseIcon, PlayIcon, XIcon } from "lucide-react";
import { useStore } from "@/lib/store";
import { cn } from "@/lib/utils";
import { AgentOrb } from "@/components/chat/agent-orb";
import { cuesFor, segmentsFor, STEPS, TOUR_UI, TRACKS } from "./tour-script";

/** Tour state lives apart from the app store: the tour only reads the page, it never changes app state. */
export const useTour = create<{ open: boolean; step: number; start(): void; close(): void; setStep(i: number): void }>((set) => ({
  open: false,
  step: 0,
  start: () => {
    try {
      localStorage.setItem("stormiq.toured", "1");
    } catch {}
    document.documentElement.classList.remove("tour-fresh"); // the invitation has been accepted: stop pulsing
    set({ open: true, step: 0 });
  },
  close: () => set({ open: false }),
  setStep: (step) => set({ step }),
}));

type Rect = { x: number; y: number; w: number; h: number };

// The recordings are a portrait avatar centred in a 16:9 frame; a 4:5 crop shows exactly the portrait
// (no side bars, no watermark), at either card size.
const CARD_W = { hero: 340, step: 288 }; // step: room for Skip + Back + Next in English, plus the Next nudge ring

function targetRect(target: string | null, pad: number): Rect | null {
  if (!target) return null;
  const el = document.querySelector<HTMLElement>(`[data-tour="${target}"]`);
  if (!el) return null;
  const r = el.getBoundingClientRect();
  if (!r.width || !r.height) return null;
  return { x: r.left - pad, y: r.top - pad, w: r.width + pad * 2, h: r.height + pad * 2 };
}

/** Where the avatar card sits: centre stage without a target, otherwise in the half of the screen the target isn't in. */
function cardPlacement(rect: Rect | null, vw: number, vh: number, cardH: number) {
  const hero = !rect;
  const w = Math.min(hero ? CARD_W.hero : CARD_W.step, vw - 32);
  if (vw < 1024) return { left: (vw - w) / 2, top: Math.max(16, vh - cardH - 16), w, hero };
  if (hero) return { left: (vw - w) / 2, top: Math.max(16, (vh - cardH) / 2), w, hero };
  // A small target (a button): the card sits right next to it, below if there is room, otherwise above.
  if (rect.w < 200 && rect.h < 120) {
    const left = Math.min(Math.max(16, rect.x + rect.w / 2 - w / 2), vw - w - 16);
    const below = rect.y + rect.h + 14;
    return { left, top: below + cardH <= vh - 16 ? below : Math.max(16, rect.y - cardH - 14), w, hero };
  }
  const targetLeft = rect.x + rect.w / 2 < vw / 2;
  const half = vw / 2;
  const left = (targetLeft ? half : 0) + (half - w) / 2;
  return { left, top: Math.max(16, Math.min(vh - cardH - 24, (vh - cardH) / 2 + 40)), w, hero };
}

export function ProductTour() {
  const open = useTour((s) => s.open);
  const lang = useStore((s) => s.lang);
  // Keyed by language: a switch mid-tour loads the other video and replays the current step in it.
  return open ? <TourRunner key={lang} /> : null;
}

function TourRunner() {
  const { close, step, setStep } = useTour();
  const lang = useStore((s) => s.lang);
  const ui = TOUR_UI[lang];
  const track = TRACKS[lang];
  const cues = useMemo(() => cuesFor(lang), [lang]);
  const segments = useMemo(() => segmentsFor(lang), [lang]);

  const [time, setTime] = useState(() => segments[step][0]);
  const [playing, setPlaying] = useState(true);
  const [hasVideo, setHasVideo] = useState(true);
  const [rect, setRect] = useState<Rect | null>(null);
  const [view, setView] = useState({ w: 1440, h: 900 });
  const [cardH, setCardH] = useState(420);

  const video = useRef<HTMLVideoElement>(null);
  const card = useRef<HTMLDivElement>(null);
  // startedAt 0 = "start counting on the next frame" (the stand-in timer used while there is no video).
  const clock = useRef({ t: segments[step][0], from: segments[step][0], startedAt: 0, end: segments[step][1], running: true });
  const last = STEPS.length - 1;
  const s = STEPS[step];

  // ---- the clock: the video's own time, or a stand-in timer while there is no video ----------------------------
  const play = useCallback(
    (i: number, from?: number) => {
      const [start, end] = segments[i];
      const at = from ?? start;
      Object.assign(clock.current, { t: at, from: at, startedAt: 0, end, running: true });
      setTime(at);
      setPlaying(true);
      const v = video.current;
      if (hasVideo && v && v.readyState > 0) {
        v.currentTime = at;
        void v.play().catch(() => setPlaying(false)); // a blocked autoplay just waits for the play button
      }
    },
    [segments, hasVideo],
  );

  const pause = useCallback(() => {
    clock.current.running = false;
    video.current?.pause();
    setPlaying(false);
  }, []);

  useEffect(() => {
    let raf = 0;
    const tick = (now: number) => {
      const c = clock.current;
      if (c.running) {
        const v = video.current;
        if (!c.startedAt) c.startedAt = now;
        c.t = hasVideo && v ? v.currentTime : c.from + (now - c.startedAt) / 1000;
        if (c.t >= c.end) {
          c.t = c.end;
          pause();
        }
        setTime(c.t);
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [hasVideo, pause]);

  /** The video is ready: start it where the clock is. */
  const onReady = () => {
    const v = video.current;
    const c = clock.current;
    if (!v) return;
    v.currentTime = c.t;
    if (c.running) void v.play().catch(() => setPlaying(false));
  };
  /** No video for this language yet: carry on with the subtitles and the stand-in timer. */
  const onMissing = () => {
    Object.assign(clock.current, { from: clock.current.t, startedAt: 0 });
    setHasVideo(false);
  };

  const go = (i: number) => {
    if (i > last) return close();
    const next = Math.max(0, i);
    setStep(next);
    play(next);
  };
  const toggle = () => {
    if (playing) return pause();
    const t = clock.current.t;
    const [start, end] = segments[step];
    play(step, t >= end - 0.05 || t < start ? start : t);
  };

  // ---- following the highlighted element ------------------------------------------------------------------------
  useLayoutEffect(() => {
    const measure = () => {
      setView({ w: window.innerWidth, h: window.innerHeight });
      setRect(targetRect(s.target, s.pad));
      if (card.current) setCardH(card.current.offsetHeight);
    };
    measure();
    const id = setInterval(measure, 250); // the layout can move under us (a banner, an answer streaming in)
    window.addEventListener("resize", measure);
    return () => {
      clearInterval(id);
      window.removeEventListener("resize", measure);
    };
  }, [s]);

  // ---- keyboard: Esc closes, arrows step (mirrored in Hebrew) ---------------------------------------------------
  const rtl = lang === "he";
  const goRef = useRef(go);
  useEffect(() => {
    goRef.current = go;
  });
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") close();
      const i = useTour.getState().step;
      if (e.key === (rtl ? "ArrowLeft" : "ArrowRight") && i < last) goRef.current(i + 1);
      if (e.key === (rtl ? "ArrowRight" : "ArrowLeft") && i > 0) goRef.current(i - 1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [close, last, rtl]);

  useEffect(() => card.current?.focus({ preventScroll: true }), []);

  // ---- what to show ---------------------------------------------------------------------------------------------
  const own = cues.filter((c) => c.step === step);
  const cue = [...own].reverse().find((c) => c.start <= time + 0.01) ?? own[0];
  const [segStart, segEnd] = segments[step];
  const progress = Math.min(1, Math.max(0, (time - segStart) / (segEnd - segStart)));
  const place = cardPlacement(rect, view.w, view.h, cardH);
  // No target: the spotlight shrinks to a point in the middle, which dims the whole screen.
  const spot = rect ?? { x: view.w / 2, y: view.h / 2, w: 0, h: 0 };
  const Fwd = rtl ? ArrowLeftIcon : ArrowRightIcon;
  const Bwd = rtl ? ArrowRightIcon : ArrowLeftIcon;

  return (
    <div className="pointer-events-none fixed inset-0 z-[60]" dir={rtl ? "rtl" : "ltr"}>
      {/* Spotlight: a hole in a dimmed screen. It never takes clicks, so the app stays explorable. */}
      <div
        aria-hidden
        className="tour-spot absolute"
        style={{ left: spot.x, top: spot.y, width: spot.w, height: spot.h, borderRadius: rect ? s.radius : 999 }}
        data-empty={rect ? undefined : ""}
      />

      <div
        ref={card}
        role="dialog"
        aria-label={ui.label}
        tabIndex={-1}
        className="tour-card pointer-events-auto absolute flex flex-col overflow-hidden rounded-[26px] border bg-popover text-popover-foreground shadow-[var(--shadow-float)] outline-none"
        style={{ left: place.left, top: place.top, width: place.w }}
      >
        <div className="flex items-center justify-between gap-3 px-4 pt-3.5 pb-3">
          <div className="flex min-w-0 items-center gap-2.5">
            <span className="truncate text-[13px] font-semibold">{ui[s.id]}</span>
            <ol className="flex items-center gap-1" aria-label={`${step + 1} / ${STEPS.length}`}>
              {STEPS.map((x, i) => (
                <li
                  key={x.id}
                  className={cn(
                    "h-1.5 rounded-full transition-all duration-500",
                    i === step ? "w-4 bg-foreground" : i < step ? "w-1.5 bg-foreground/45" : "w-1.5 bg-foreground/15",
                  )}
                />
              ))}
            </ol>
          </div>
          <button
            onClick={close}
            aria-label={ui.close}
            className="grid size-7 shrink-0 place-items-center rounded-full text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
          >
            <XIcon className="size-4" />
          </button>
        </div>

        {/* The avatar: a 4:5 crop from the centre of the video. Click to pause or resume. */}
        <button
          onClick={toggle}
          aria-label={playing ? ui.pause : ui.play}
          className="group relative mx-3 aspect-[4/5] overflow-hidden rounded-[18px] bg-[#14181a]"
        >
          {hasVideo ? (
            <video
              ref={video}
              src={track.video}
              playsInline
              preload="auto"
              onLoadedMetadata={onReady}
              onError={onMissing}
              className="absolute inset-0 size-full object-cover"
            />
          ) : (
            <div className="absolute inset-0 grid place-items-center">
              <div className="flex flex-col items-center gap-3 text-[12px] text-white/55">
                <AgentOrb size={place.hero ? 84 : 56} active={playing} />
                {ui.noVideo}
              </div>
            </div>
          )}
          <span className="absolute end-2.5 bottom-3 grid size-8 place-items-center rounded-full bg-black/45 text-white opacity-0 backdrop-blur-sm transition-opacity group-hover:opacity-100 group-focus-visible:opacity-100 data-[paused]:opacity-100" data-paused={playing ? undefined : ""}>
            {playing ? <PauseIcon className="size-3.5" /> : <PlayIcon className="size-3.5 fill-current" />}
          </span>
          <span aria-hidden className="absolute inset-x-0 bottom-0 h-[3px] bg-white/15">
            <span className="block h-full origin-left bg-[var(--iris)] rtl:origin-right" style={{ transform: `scaleX(${progress})` }} />
          </span>
        </button>

        {/* Subtitles, in step with the video. */}
        <p
          key={cue.text}
          aria-live="polite"
          dir="auto"
          className="status-in min-h-[4.6em] px-4 pt-3 text-[15px] leading-snug font-medium text-balance"
        >
          {cue.text}
        </p>

        <div className="flex items-center justify-between gap-2 px-3 pt-2 pb-3">
          {step < last ? (
            <button onClick={() => go(last)} className="rounded-full px-2.5 py-1.5 text-[13px] font-medium whitespace-nowrap text-muted-foreground transition-colors hover:text-foreground">
              {ui.skip}
            </button>
          ) : (
            <span />
          )}
          <div className="flex items-center gap-1.5">
            {step > 0 && (
              <button
                onClick={() => go(step - 1)}
                className="inline-flex h-9 items-center gap-1.5 rounded-full border px-3.5 text-[13px] font-medium transition-colors hover:bg-muted"
              >
                <Bwd className="size-3.5" />
                {ui.back}
              </button>
            )}
            <button
              onClick={() => go(step + 1)}
              className={cn(
                "inline-flex h-9 items-center gap-1.5 rounded-full bg-primary px-4 text-[13px] font-semibold text-primary-foreground shadow-[var(--shadow-button)] transition-all hover:opacity-90 active:scale-95",
                !playing && "tour-nudge",
              )}
            >
              {step === last ? ui.finish : ui.next}
              {step < last && <Fwd className="size-3.5" />}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
