"use client";

import { useRef } from "react";
import gsap from "gsap";
import { useGSAP } from "@gsap/react";
import { cn } from "@/lib/utils";

gsap.registerPlugin(useGSAP);

/**
 * StormIQ's presence: a small pressure system. Isobar rings around a core that carries the weather spectrum.
 * Idle, it is still. While the agent works, the core turns and the isobars breathe.
 */
export function AgentOrb({ size = 28, active = false, className }: { size?: number; active?: boolean; className?: string }) {
  const root = useRef<HTMLDivElement>(null);
  useGSAP(
    () => {
      if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
      if (!active) {
        gsap.to(".core", { "--spin": "0deg", duration: 0.6, ease: "power2.out" });
        gsap.to(".iso", { scale: 1, opacity: 0.5, duration: 0.6, ease: "power2.out" });
        return;
      }
      gsap.fromTo(".core", { "--spin": "0deg" }, { "--spin": "360deg", duration: 2.4, ease: "none", repeat: -1 });
      gsap.to(".iso", {
        scale: 1.18,
        opacity: 0.15,
        duration: 1.3,
        ease: "sine.inOut",
        stagger: { each: 0.22, repeat: -1, yoyo: true },
      });
    },
    { dependencies: [active], scope: root, revertOnUpdate: true },
  );
  return (
    <div
      ref={root}
      aria-hidden="true"
      className={cn("relative grid shrink-0 place-items-center", className)}
      style={{ width: size, height: size }}
    >
      <svg viewBox="0 0 40 40" className="absolute inset-0 size-full overflow-visible">
        {[19, 15.5, 12].map((r, i) => (
          <ellipse
            key={r}
            className="iso origin-center [transform-box:fill-box]"
            cx="20"
            cy="20"
            rx={r}
            ry={r * 0.86}
            transform={`rotate(${-18 + i * 14} 20 20)`}
            fill="none"
            stroke="var(--iris)"
            strokeOpacity={0.5}
            strokeWidth={1}
          />
        ))}
      </svg>
      <div className="core agent-light rounded-full blur-[0.5px]" style={{ width: size * 0.42, height: size * 0.42 }} />
    </div>
  );
}
