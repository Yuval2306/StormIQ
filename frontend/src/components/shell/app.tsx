"use client";

import { ProductTour } from "@/components/tour/product-tour";
import { useEffect, useState } from "react";
import { ClockAlertIcon, LockIcon } from "lucide-react";
import { useStore } from "@/lib/store";
import { api } from "@/lib/api";
import { dict } from "@/lib/i18n";
import { Button } from "@/components/ui/button";
import { ChatPanel } from "@/components/chat/chat-panel";
import { AgentOrb } from "@/components/chat/agent-orb";
import { StormMap } from "@/components/map/storm-map";
import { MapBottomControls, MapTopControls } from "@/components/map/map-controls";
import { Header } from "./header";
import { HubSheet } from "./hub-sheet";

function Login() {
  const lang = useStore((s) => s.lang);
  const init = useStore((s) => s.init);
  const t = dict[lang];
  const [pw, setPw] = useState("");
  const [err, setErr] = useState<string | null>(null);
  return (
    <div className="grid h-full place-items-center bg-background [background-image:var(--aura)] px-6">
      <form
        className="flex w-full max-w-sm flex-col items-center gap-6"
        onSubmit={async (e) => {
          e.preventDefault();
          try {
            if (await api.login(pw)) void init();
            else setErr(t.wrongPassword);
          } catch {
            setErr(t.tooMany);
          }
        }}
      >
        <AgentOrb size={72} />
        <div className="text-center">
          <h1 className="text-3xl font-semibold tracking-[-0.03em]">StormIQ</h1>
          <p className="mt-1 text-sm text-muted-foreground">{t.appTagline}</p>
        </div>
        <label className="w-full">
          <span className="sr-only">{t.password}</span>
          <input
            type="password"
            autoFocus
            value={pw}
            onChange={(e) => setPw(e.target.value)}
            placeholder={t.password}
            className="h-12 w-full rounded-2xl border bg-card px-4 text-[16px] outline-none focus:border-[var(--iris)]"
          />
        </label>
        {err && <p className="-mt-3 text-sm text-destructive">{err}</p>}
        <Button type="submit" size="lg" className="h-12 w-full rounded-2xl text-[15px]">
          <LockIcon data-icon="inline-start" />
          {t.signIn}
        </Button>
      </form>
    </div>
  );
}

export function App() {
  const auth = useStore((s) => s.auth);
  const loadError = useStore((s) => s.loadError);
  const operational = useStore((s) => s.operational);
  const lang = useStore((s) => s.lang);
  const init = useStore((s) => s.init);

  useEffect(() => {
    void init();
    const id = setInterval(() => void useStore.getState().loadOperational(), 120_000);
    return () => clearInterval(id);
  }, [init]);

  if (auth === "needed") return <Login />;

  return (
    <div className="flex h-full flex-col bg-background [background-image:var(--aura)] lg:grid lg:grid-cols-2">
      {/* Two equal halves: the conversation, and the map it drives. */}
      <aside className="order-2 flex min-h-0 min-w-0 flex-1 flex-col lg:order-none">
        <Header />
        {loadError && (
          <p role="alert" className="mx-auto mb-2 w-[calc(100%-3rem)] max-w-[42rem] rounded-2xl border border-destructive/25 bg-destructive/[0.06] px-4 py-2.5 text-[13px] leading-snug">{dict[lang].loadError}</p>
        )}
        {operational?.stale && (
          <p role="status" className="mx-auto mb-2 flex w-[calc(100%-3rem)] max-w-[42rem] items-start gap-2.5 rounded-2xl border border-[color-mix(in_oklab,var(--warn)_30%,transparent)] bg-[color-mix(in_oklab,var(--warn)_8%,transparent)] px-4 py-2.5 text-[13px] leading-snug">
            <ClockAlertIcon className="mt-px size-4 shrink-0 text-[var(--warn)]" aria-hidden />
            {dict[lang].staleData(
              operational.updated_at
                ? new Date(operational.updated_at).toLocaleString(lang === "he" ? "he-IL" : "en-US", {
                    dateStyle: "medium",
                    timeStyle: "short",
                  })
                : "–",
            )}
          </p>
        )}
        <ChatPanel />
      </aside>
      {/* The map responds to the conversation. */}
      <main data-tour="map" className="relative order-1 h-[42vh] min-w-0 shrink-0 overflow-hidden lg:order-none lg:m-3 lg:ms-0 lg:h-auto lg:rounded-[28px] lg:border lg:shadow-[var(--shadow-float)]">
        <StormMap />
        <MapTopControls />
        <MapBottomControls />
      </main>
      <HubSheet />
      <ProductTour />
    </div>
  );
}
