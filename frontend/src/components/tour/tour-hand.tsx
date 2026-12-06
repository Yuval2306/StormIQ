"use client";

import { useRef } from "react";
import gsap from "gsap";
import { useGSAP } from "@gsap/react";
import { PointerIcon } from "lucide-react";

gsap.registerPlugin(useGSAP);

/**
 * A white-gloved hand under the Take a Tour button that taps it, for visitors who have not opened the tour yet.
 * Visibility is pure CSS: it shows only while <html> has "tour-fresh" (set by the boot script in layout.tsx,
 * removed when the tour starts), so it never flashes for returning visitors and needs no state.
 */
export function TourHand() {
  const root = useRef<HTMLSpanElement>(null);
  useGSAP(
    () => {
      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        // Arrive once: rise in from below with a slight turn, after the page has settled.
        gsap.from(".hand", { y: 16, rotate: -14, opacity: 0, duration: 0.8, delay: 1.4, ease: "back.out(1.7)" });
        // Then a double tap every few seconds: press, release, press, release, and a ripple at the fingertip.
        const tl = gsap.timeline({ repeat: -1, repeatDelay: 2.2, delay: 2.6 });
        tl.to(".hand", { y: -5, scale: 0.92, duration: 0.16, ease: "power2.in" })
          .to(".hand", { y: 0, scale: 1, duration: 0.3, ease: "power3.out" })
          .fromTo(".ripple", { scale: 0.3, opacity: 0.7 }, { scale: 2.2, opacity: 0, duration: 0.7, ease: "power2.out" }, "<-0.12")
          .to(".hand", { y: -4, scale: 0.94, duration: 0.14, ease: "power2.in" }, "-=0.42")
          .to(".hand", { y: 0, scale: 1, duration: 0.45, ease: "elastic.out(1, 0.5)" });
      });
      return () => mm.revert();
    },
    { scope: root },
  );
  return (
    <span ref={root} aria-hidden className="tour-hand">
      <span className="ripple" />
      <span className="hand">
        <PointerIcon strokeWidth={1.6} />
      </span>
    </span>
  );
}
