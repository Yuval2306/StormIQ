"use client";

import { useRef } from "react";
import gsap from "gsap";
import { useGSAP } from "@gsap/react";
import { ArrowUpRightIcon, CalendarDaysIcon, CircleHelpIcon, GitCompareArrowsIcon, SnowflakeIcon } from "lucide-react";
import {
  MessageScroller,
  MessageScrollerButton,
  MessageScrollerContent,
  MessageScrollerItem,
  MessageScrollerProvider,
  MessageScrollerViewport,
} from "@/components/ui/message-scroller";
import { useStore } from "@/lib/store";
import { dict } from "@/lib/i18n";
import { levelIndex } from "@/lib/risk";
import { AgentOrb } from "./agent-orb";
import { AssistantTurn, UserTurn } from "./turn";
import { Composer } from "./composer";

gsap.registerPlugin(useGSAP);

/** Isobars around a low: closed contours, slightly irregular like a real pressure field. */
const ISOBARS = Array.from({ length: 6 }, (_, k) => {
  const pts = Array.from({ length: 72 }, (_, j) => {
    const a = (j / 72) * Math.PI * 2;
    const r = (46 + k * 34) * (1 + 0.1 * Math.sin(3 * a + k * 0.7) + 0.05 * Math.cos(2 * a - k * 0.4));
    return `${(520 + r * Math.cos(a) * 1.25).toFixed(1)},${(150 + r * Math.sin(a) * 0.82).toFixed(1)}`;
  });
  return `M${pts.join("L")}Z`;
});

function IsobarField() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 640 420"
      className="pointer-events-none absolute -top-10 end-[-12%] -z-10 w-[min(44rem,120%)] text-[var(--iris)] opacity-[0.22] rtl:-scale-x-100 dark:opacity-[0.28]"
      style={{ maskImage: "radial-gradient(closest-side, black 55%, transparent)" }}
    >
      {ISOBARS.map((d, i) => (
        <path
          key={i}
          d={d}
          pathLength={1}
          className="isobar"
          style={{ animationDelay: `${0.15 + i * 0.12}s` }}
          fill="none"
          stroke="currentColor"
          strokeWidth={i === 0 ? 1.4 : 1}
        />
      ))}
    </svg>
  );
}

const SUGGESTION_ICONS = [SnowflakeIcon, GitCompareArrowsIcon, CalendarDaysIcon, CircleHelpIcon];

function Welcome() {
  const lang = useStore((s) => s.lang);
  const ask = useStore((s) => s.ask);
  const operational = useStore((s) => s.operational);
  const t = dict[lang];
  const ref = useRef<HTMLDivElement>(null);
  const high = Object.values(operational?.hubs ?? {}).filter((h) => levelIndex(h.level) >= 2).length;

  // The one orchestrated entrance: orb, then headline, then the ways in.
  useGSAP(
    () => {
      const tl = gsap.timeline({ defaults: { ease: "expo.out" } });
      tl.from(".w-orb", { autoAlpha: 0, scale: 0.6, duration: 1.1 })
        .from(".w-title", { autoAlpha: 0, y: 18, duration: 0.9 }, "-=0.75")
        .from(".w-body", { autoAlpha: 0, y: 12, duration: 0.8 }, "-=0.65")
        .from(".w-chip", { autoAlpha: 0, y: 8, duration: 0.6, stagger: 0.06 }, "-=0.55");
    },
    { scope: ref },
  );

  return (
    <div ref={ref} className="relative isolate mx-auto flex min-h-full w-full max-w-[42rem] flex-col justify-center py-10">
      <IsobarField />
      <AgentOrb size={56} className="w-orb mb-7" active={false} />
      <h1 className="w-title text-balance text-[clamp(2rem,2.7vw,2.75rem)] font-semibold leading-[1.06] tracking-[-0.038em] [[dir=rtl]_&]:tracking-[-0.01em]">
        {t.welcomeTitle}
      </h1>
      <p className="w-body mt-4 max-w-[33rem] text-pretty text-[16px] leading-[1.65] text-muted-foreground">{t.welcomeBody}</p>
      {operational && (
        <p className="w-body mt-6 inline-flex w-fit items-center gap-2.5 rounded-full border bg-card/70 py-1.5 pe-3.5 ps-3 text-[13px] backdrop-blur-sm">
          <span className="relative flex size-2">
            <span
              className="absolute inline-flex size-full animate-ping rounded-full opacity-60"
              style={{ background: high ? "var(--destructive)" : "var(--good)" }}
            />
            <span className="relative inline-flex size-2 rounded-full" style={{ background: high ? "var(--destructive)" : "var(--good)" }} />
          </span>
          <span className="text-muted-foreground">{t.liveNow}</span>
          <span className="h-3 w-px bg-border" aria-hidden />
          <span className="font-medium">{high ? t.hubsAtHigh(high) : t.allClear}</span>
        </p>
      )}
      <div className="mt-10">
        <p className="w-body mb-1.5 text-[13px] text-muted-foreground">{t.tryAsking}</p>
        <ul className="flex flex-col">
          {t.suggestions.map((s, i) => {
            const Icon = SUGGESTION_ICONS[i % SUGGESTION_ICONS.length];
            return (
              <li key={s} className="w-chip border-b border-[var(--hairline)] last:border-b-0">
                <button
                  onClick={() => void ask(s)}
                  className="group -mx-3 flex w-[calc(100%+1.5rem)] items-center gap-3.5 rounded-2xl px-3 py-3 text-start text-[15px] leading-snug transition-colors hover:bg-muted/70"
                >
                  <span className="grid size-8 shrink-0 place-items-center rounded-xl border bg-card text-muted-foreground transition-colors group-hover:border-[color-mix(in_oklab,var(--iris)_40%,var(--border))] group-hover:text-[var(--iris)]">
                    <Icon className="size-4" />
                  </span>
                  <span className="flex-1">{s}</span>
                  <ArrowUpRightIcon className="size-4 shrink-0 text-muted-foreground opacity-0 transition-all group-hover:-translate-y-0.5 group-hover:translate-x-0.5 group-hover:opacity-100 group-focus-visible:opacity-100 rtl:-scale-x-100 rtl:group-hover:-translate-x-0.5" />
                </button>
              </li>
            );
          })}
        </ul>
      </div>
    </div>
  );
}

export function ChatPanel() {
  const turns = useStore((s) => s.turns);
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="relative min-h-0 flex-1">
        {turns.length === 0 ? (
          <div className="h-full overflow-y-auto overflow-x-hidden px-6 sm:px-10">
            <Welcome />
          </div>
        ) : (
          <MessageScrollerProvider autoScroll>
            <MessageScroller>
              <MessageScrollerViewport className="px-6 sm:px-10">
                <MessageScrollerContent className="mx-auto max-w-[42rem] gap-10 py-8">
                  {turns.map((turn, i) => (
                    <MessageScrollerItem key={turn.id} messageId={turn.id} scrollAnchor>
                      <div className="flex flex-col gap-5">
                        <UserTurn text={turn.question} />
                        <AssistantTurn turn={turn} isLast={i === turns.length - 1} />
                      </div>
                    </MessageScrollerItem>
                  ))}
                </MessageScrollerContent>
              </MessageScrollerViewport>
              <MessageScrollerButton />
            </MessageScroller>
          </MessageScrollerProvider>
        )}
      </div>
      <div className="mx-auto w-full max-w-[calc(42rem+5rem)] px-6 pb-5 pt-2 sm:px-10">
        <Composer large={turns.length === 0} />
      </div>
    </div>
  );
}
