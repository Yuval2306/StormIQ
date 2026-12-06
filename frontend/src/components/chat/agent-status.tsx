"use client";

import { useEffect, useState } from "react";
import { dict } from "@/lib/i18n";
import { useStore } from "@/lib/store";
import type { ChatTurn } from "@/lib/types";

const ROTATE_MS = 2400;

/** The wordmark while the agent works: a light rolls through the letters like a wave. */
export function WaveWord({ text = "StormIQ" }: { text?: string }) {
  return (
    <span className="wave-word" aria-hidden="true" dir="ltr">
      {[...text].map((ch, i) => (
        <span key={i} style={{ ["--i" as string]: i }}>
          {ch}
        </span>
      ))}
    </span>
  );
}

/** Which stage the turn is in: before any tool, running a tool, or composing the answer. */
function phaseOf(turn: ChatTurn): string {
  if (!turn.steps.length) return "start";
  const last = turn.steps[turn.steps.length - 1];
  return last.done ? "writing" : last.tool;
}

/**
 * "StormIQ" with a status line that follows the agent: it names the tool actually running and rotates
 * through what that tool does, then switches to writing and checking once the data is in.
 */
export function AgentWorking({ turn }: { turn: ChatTurn }) {
  const lang = useStore((s) => s.lang);
  const t = dict[lang];
  const phase = phaseOf(turn);
  const lines = t.status[phase] ?? [turn.steps.at(-1)?.label.replace(/…$/, "") ?? t.status.start[0]];
  const [tick, setTick] = useState({ phase, i: 0 });
  if (tick.phase !== phase) setTick({ phase, i: 0 }); // a new phase starts at its first line

  useEffect(() => {
    if (lines.length < 2) return;
    const id = setInterval(() => setTick((s) => ({ ...s, i: s.i + 1 })), ROTATE_MS);
    return () => clearInterval(id);
  }, [phase, lines.length]);

  // Hold on the last line rather than looping back, so the status never seems to go backwards.
  const line = lines[Math.min(tick.i, lines.length - 1)];
  return (
    <div className="flex min-w-0 items-baseline gap-2.5 text-[15px]" role="status" aria-live="polite">
      <WaveWord text={t.agentName} />
      <span className="sr-only">{t.agentName}:</span>
      <span key={`${phase}-${tick.i}`} className="status-in truncate text-[14px] text-muted-foreground">
        {line}
      </span>
    </div>
  );
}
