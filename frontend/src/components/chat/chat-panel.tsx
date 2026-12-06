"use client";

import { useRef } from "react";
import gsap from "gsap";
import { useGSAP } from "@gsap/react";
import { ArrowUpRightIcon } from "lucide-react";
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
        .from(".w-chip", { autoAlpha: 0, y: 10, duration: 0.6, stagger: 0.06 }, "-=0.55");
    },
    { scope: ref },
  );

  return (
    <div ref={ref} className="mx-auto flex min-h-full w-full max-w-[40rem] flex-col justify-center px-2 py-10">
      <AgentOrb size={64} className="w-orb mb-8" active={false} />
      <h1 className="w-title text-balance text-[clamp(1.9rem,2.6vw,2.6rem)] font-semibold leading-[1.08] tracking-[-0.035em]">
        {t.welcomeTitle}
      </h1>
      <p className="w-body mt-4 max-w-[34rem] text-pretty text-[16px] leading-relaxed text-muted-foreground">{t.welcomeBody}</p>
      {operational && (
        <p className="w-body mt-5 inline-flex items-center gap-2 text-sm">
          <span className="relative flex size-2">
            <span className="absolute inline-flex size-full animate-ping rounded-full bg-[var(--destructive)] opacity-60" />
            <span className="relative inline-flex size-2 rounded-full bg-[var(--destructive)]" />
          </span>
          {high ? t.hubsAtHigh(high) : t.allClear}
        </p>
      )}
      <div className="mt-8 grid gap-2 sm:grid-cols-2">
        {t.suggestions.map((s) => (
          <button
            key={s}
            onClick={() => void ask(s)}
            className="w-chip group flex items-start justify-between gap-3 rounded-2xl border bg-card/60 px-4 py-3.5 text-start text-[15px] leading-snug transition-colors hover:border-[color-mix(in_oklab,var(--iris)_45%,var(--border))] hover:bg-card"
          >
            <span>{s}</span>
            <ArrowUpRightIcon className="mt-0.5 size-4 shrink-0 text-muted-foreground transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5 group-hover:text-[var(--iris)] rtl:-scale-x-100" />
          </button>
        ))}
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
          <div className="h-full overflow-y-auto px-6 sm:px-10">
            <Welcome />
          </div>
        ) : (
          <MessageScrollerProvider autoScroll>
            <MessageScroller>
              <MessageScrollerViewport className="px-6 sm:px-10">
                <MessageScrollerContent className="mx-auto max-w-[46rem] gap-8 py-8">
                  {turns.map((turn, i) => (
                    <MessageScrollerItem key={turn.id} messageId={turn.id} scrollAnchor>
                      <div className="flex flex-col gap-6">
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
      <div className="mx-auto w-full max-w-[46rem] px-6 pb-6 pt-2 sm:px-10">
        <Composer large={turns.length === 0} />
      </div>
    </div>
  );
}
