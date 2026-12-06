"use client";

import { useRef } from "react";
import gsap from "gsap";
import { useGSAP } from "@gsap/react";
import { cn } from "@/lib/utils";
import type { Lens } from "@/lib/types";

gsap.registerPlugin(useGSAP);

const RISK = ["var(--risk-1)", "var(--risk-2)", "var(--risk-3)", "var(--risk-4)", "var(--risk-5)"];
const OP = ["var(--faint)", "var(--warn)", "var(--risk-4)", "var(--destructive)"];

export function HubChip(props: {
  id: string;
  x: number;
  y: number;
  name: string;
  value: string | null;
  tier: number;
  lens: Lens;
  emphasis: boolean;
}) {
  // GSAP animates the inner chip only: the wrapper's transform carries the map position,
  // and a tween on it would take that transform over and leave the chip behind when the camera moves.
  const ref = useRef<HTMLDivElement>(null);
  useGSAP(
    () => {
      if (!props.emphasis) return;
      gsap.from(ref.current, { autoAlpha: 0, y: 6, scale: 0.92, duration: 0.45, ease: "power3.out" });
    },
    { dependencies: [props.emphasis], scope: ref },
  );
  const color = props.tier < 0 ? "var(--faint)" : props.lens === "operational" ? OP[props.tier] : RISK[props.tier];
  return (
    <div
      className="absolute will-change-transform"
      style={{ transform: `translate3d(${props.x}px, ${props.y}px, 0)` }}
    >
      {props.emphasis ? (
        <div ref={ref} className="glass -translate-x-1/2 -translate-y-[calc(100%+18px)] flex items-center gap-2 whitespace-nowrap rounded-full py-1 ps-2.5 pe-3 text-[13px]">
          <span className="size-2 rounded-full" style={{ background: color }} />
          <span className="font-medium" dir="auto">{props.name}</span>
          {props.value && <span className="num text-muted-foreground">{props.value}</span>}
        </div>
      ) : (
        <div
          dir="auto"
          className={cn(
            "-translate-x-1/2 translate-y-2 whitespace-nowrap text-[11px] font-medium text-muted-foreground",
            "[text-shadow:0_0_3px_var(--background),0_0_6px_var(--background)]",
          )}
        >
          {props.name}
        </div>
      )}
    </div>
  );
}
