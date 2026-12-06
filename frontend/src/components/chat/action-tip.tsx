"use client";

import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";

/** Quiet icon buttons under an answer; the label lives in a tooltip. */
export const ACTION =
  "grid size-8 place-items-center rounded-lg transition-colors hover:bg-muted hover:text-foreground aria-pressed:text-foreground";

export function ActionTip({ label, children }: { label: string; children: React.ReactElement }) {
  return (
    <Tooltip>
      <TooltipTrigger render={children} />
      <TooltipContent>{label}</TooltipContent>
    </Tooltip>
  );
}
