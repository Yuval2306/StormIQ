"use client";

import { memo, useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import gsap from "gsap";
import { useGSAP } from "@gsap/react";
import { CheckIcon, CopyIcon, LoaderIcon, RotateCcwIcon, ShieldAlertIcon, ShieldCheckIcon, SquareIcon, Volume2Icon } from "lucide-react";
import { speak, stopSpeaking, VoiceError } from "@/lib/voice";
import { Bubble, BubbleContent } from "@/components/ui/bubble";
import { Message, MessageContent } from "@/components/ui/message";
import { Trace, TraceIcon, TraceLine, TraceTitle } from "@/components/ui/trace";
import { Button } from "@/components/ui/button";
import { DataCard } from "@/components/cards/cards";
import { useStore } from "@/lib/store";
import { dict } from "@/lib/i18n";
import type { ChatTurn } from "@/lib/types";
import { AgentOrb } from "./agent-orb";
import { AgentWorking } from "./agent-status";
import { ACTION, ActionTip } from "./action-tip";
import { AnswerSources, ViewDataButton } from "./answer-sources";

gsap.registerPlugin(useGSAP);

const Answer = memo(function Answer({ text }: { text: string }) {
  return (
    <div className="prose-answer" dir="auto">
      <ReactMarkdown remarkPlugins={[remarkGfm]}>{text}</ReactMarkdown>
    </div>
  );
});

export function UserTurn({ text }: { text: string }) {
  const ref = useRef<HTMLDivElement>(null);
  useGSAP(() => gsap.from(ref.current, { autoAlpha: 0, y: 10, duration: 0.45, ease: "power3.out" }), { scope: ref });
  return (
    <Message align="end" ref={ref}>
      <MessageContent>
        <Bubble variant="secondary" align="end">
          <BubbleContent className="max-w-[32rem] rounded-[22px] px-4 py-2.5 text-[15.5px] leading-relaxed" dir="auto">
            {text}
          </BubbleContent>
        </Bubble>
      </MessageContent>
    </Message>
  );
}

export function AssistantTurn({ turn, isLast }: { turn: ChatTurn; isLast: boolean }) {
  const lang = useStore((s) => s.lang);
  const ask = useStore((s) => s.ask);
  const t = dict[lang];
  const [copied, setCopied] = useState(false);
  const streaming = turn.status === "streaming";
  const working = streaming && !turn.answer;
  const doneSteps = turn.steps.filter((s) => s.done);

  return (
    <Message align="start" className="w-full">
      <MessageContent className="w-full max-w-none gap-4">
        <div className="flex min-h-7 items-center gap-3">
          <AgentOrb size={24} active={streaming} />
          {working ? (
            <AgentWorking turn={turn} />
          ) : (
            <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1">
              <span className="text-[14px] font-semibold tracking-[-0.01em]">{t.agentName}</span>
              {doneSteps.length > 0 && (
                <Trace className="w-auto flex-row flex-wrap gap-x-3 gap-y-1">
                  {doneSteps.map((s, i) => (
                    <TraceLine key={i}>
                      <TraceIcon>
                        <CheckIcon className="text-[var(--good)]" />
                      </TraceIcon>
                      <TraceTitle className="text-[12.5px]">{s.label.replace(/…$/, "")}</TraceTitle>
                    </TraceLine>
                  ))}
                </Trace>
              )}
            </div>
          )}
        </div>

        {turn.answer && (
          <div className="relative">
            <Answer text={turn.answer} />
            {streaming && <span aria-hidden className="ms-0.5 inline-block h-[1em] w-[2px] translate-y-[2px] animate-pulse rounded-full bg-[var(--iris)]" />}
          </div>
        )}

        {turn.cards.length > 0 && (
          <div className="flex flex-col gap-3">
            {turn.cards.map((c) => (
              <DataCard key={c.id} card={c} />
            ))}
          </div>
        )}

        {turn.status === "error" && turn.error && (
          <div className="flex items-center justify-between gap-3 rounded-2xl border border-destructive/25 bg-destructive/[0.06] px-4 py-3 text-[14px]">
            <span>{turn.error.message}</span>
            {isLast && turn.error.code !== "daily_limit" && turn.error.code !== "not_configured" && (
              <Button variant="outline" size="sm" onClick={() => ask(turn.question)}>
                <RotateCcwIcon data-icon="inline-start" />
                {t.retry}
              </Button>
            )}
          </div>
        )}

        {turn.status === "done" && turn.answer && (
          <div className="-ms-1.5 flex flex-wrap items-center gap-1 text-muted-foreground">
            <ActionTip label={copied ? t.copied : t.copy}>
              <button
                className={ACTION}
                aria-label={t.copy}
                onClick={() => {
                  void navigator.clipboard.writeText(turn.answer);
                  setCopied(true);
                  setTimeout(() => setCopied(false), 1500);
                }}
              >
                {copied ? <CheckIcon className="size-4 text-[var(--good)]" /> : <CopyIcon className="size-4" />}
              </button>
            </ActionTip>
            <ListenButton text={turn.answer} />
            {turn.evidence && <ViewDataButton evidence={turn.evidence} />}
            {turn.grounded ? (
              <span className="ms-1.5 inline-flex items-center gap-1.5 rounded-full bg-[color-mix(in_oklab,var(--good)_10%,transparent)] px-2.5 py-1 text-[12px] text-[var(--good)]">
                <ShieldCheckIcon className="size-3.5" />
                {turn.revised ? t.revised : t.verified}
              </span>
            ) : turn.grounded === false ? (
              <span className="ms-1.5 inline-flex items-center gap-1.5 rounded-full bg-[color-mix(in_oklab,var(--warn)_10%,transparent)] px-2.5 py-1 text-[12px] text-[var(--warn)]">
                <ShieldAlertIcon className="size-3.5" />
                {t.unverified(turn.ungrounded?.length ? turn.ungrounded.join(", ") : "—")}
              </span>
            ) : null}
          </div>
        )}

        {turn.status === "done" && turn.sources && turn.sources.length > 0 && <AnswerSources sources={turn.sources} />}
      </MessageContent>
    </Message>
  );
}

/** Read an answer aloud (Azure neural voice in the answer's own language). */
function ListenButton({ text }: { text: string }) {
  const uiLang = useStore((s) => s.lang);
  const t = dict[uiLang];
  const [state, setState] = useState<"idle" | "loading" | "playing">("idle");
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => () => stopSpeaking(), []);
  const lang = /[֐-׿]/.test(text) ? "he" : "en";
  return (
    <>
      <ActionTip label={state === "loading" ? t.loadingVoice : state === "playing" ? t.stopListening : t.listen}>
      <button
        className={ACTION}
        aria-label={state === "playing" ? t.stopListening : t.listen}
        aria-pressed={state === "playing"}
        onClick={async () => {
          if (state !== "idle") {
            stopSpeaking();
            setState("idle");
            return;
          }
          setErr(null);
          setState("loading");
          try {
            await speak(text, lang, () => setState("idle"));
            setState("playing");
          } catch (e) {
            setState("idle");
            if (!(e instanceof DOMException && e.name === "AbortError"))
              setErr(t.voiceErr[e instanceof VoiceError && e.code !== "denied" ? e.code : "service"]);
          }
        }}
      >
        {state === "loading" ? (
          <LoaderIcon className="size-4 animate-spin" />
        ) : state === "playing" ? (
          <SquareIcon className="size-3.5 fill-current text-[var(--iris)]" />
        ) : (
          <Volume2Icon className="size-4" />
        )}
      </button>
      </ActionTip>
      {err && <span className="px-1 text-xs text-[var(--warn)]">{err}</span>}
    </>
  );
}

