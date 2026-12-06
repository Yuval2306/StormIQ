"use client";

import { useRef, useState, type ReactNode } from "react";
import gsap from "gsap";
import { useGSAP } from "@gsap/react";
import { cn } from "@/lib/utils";
import { useStore } from "@/lib/store";

gsap.registerPlugin(useGSAP);

export function CardFrame(props: {
  title: ReactNode;
  subtitle?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
  className?: string;
}) {
  const ref = useRef<HTMLElement>(null);
  useGSAP(
    () => {
      gsap.from(ref.current, { autoAlpha: 0, y: 14, scale: 0.985, duration: 0.6, ease: "expo.out" });
      // Bars and marks grow from their baseline once, so the eye lands on magnitude.
      gsap.from("[data-grow]", {
        scaleX: 0,
        transformOrigin: "var(--grow-origin, left) center",
        duration: 0.9,
        ease: "expo.out",
        stagger: 0.03,
        delay: 0.1,
      });
      gsap.from("[data-pop]", { autoAlpha: 0, scale: 0.4, duration: 0.5, ease: "back.out(2)", stagger: 0.015, delay: 0.15 });
    },
    { scope: ref },
  );
  return (
    <section
      ref={ref}
      className={cn(
        "rounded-[22px] border bg-card p-4 shadow-[var(--shadow-card)] sm:p-5",
        "[[dir=rtl]_&]:[--grow-origin:right]",
        props.className,
      )}
    >
      <header className="mb-4 flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="text-[15px] font-semibold leading-snug tracking-[-0.012em]">{props.title}</h3>
          {props.subtitle && <p className="num mt-1 text-[12.5px] leading-relaxed text-muted-foreground">{props.subtitle}</p>}
        </div>
        {props.actions && <div className="flex shrink-0 gap-1">{props.actions}</div>}
      </header>
      {props.children}
      {props.footer && <footer className="mt-4 border-t border-[var(--hairline)] pt-3 text-xs leading-relaxed text-muted-foreground">{props.footer}</footer>}
    </section>
  );
}

/** A floating tooltip that follows the pointer inside a chart. */
export function useHoverTip() {
  const [tip, setTip] = useState<{ x: number; y: number; content: ReactNode } | null>(null);
  const node = tip ? (
    <div
      role="tooltip"
      className="glass pointer-events-none fixed z-50 max-w-64 -translate-x-1/2 -translate-y-[calc(100%+12px)] rounded-xl px-3 py-2 text-xs"
      style={{ left: tip.x, top: tip.y }}
    >
      {tip.content}
    </div>
  ) : null;
  return {
    node,
    bind: (content: ReactNode) => ({
      onPointerMove: (e: React.PointerEvent) => setTip({ x: e.clientX, y: e.clientY, content }),
      onPointerLeave: () => setTip(null),
      onFocus: (e: React.FocusEvent) => {
        const r = (e.target as HTMLElement).getBoundingClientRect();
        setTip({ x: r.left + r.width / 2, y: r.top, content });
      },
      onBlur: () => setTip(null),
    }),
  };
}

export function useHubName() {
  const strategic = useStore((s) => s.strategic);
  const lang = useStore((s) => s.lang);
  return (id: string, fallback?: string) => {
    const h = strategic?.hubs.find((x) => x.hub.id === id)?.hub;
    return h ? (lang === "he" ? h.name_he : h.name_en) : (fallback ?? id);
  };
}
