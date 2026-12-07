"use client";

import { ProductTour } from "@/components/tour/product-tour";
import { useEffect } from "react";
import { ClockAlertIcon } from "lucide-react";
import { useStore } from "@/lib/store";
import { dict } from "@/lib/i18n";
import { ChatPanel } from "@/components/chat/chat-panel";
import { StormMap } from "@/components/map/storm-map";
import { MapBottomControls, MapTopControls } from "@/components/map/map-controls";
import { Header } from "./header";
import { HubSheet } from "./hub-sheet";
import { Login } from "./login";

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

  // The server already sends signed-out visitors to /login (src/proxy.ts). Until this page's own session
  // check answers, nothing of the dashboard renders; a session that expires mid-visit shows the login here.
  if (auth === "unknown") return <div className="h-full bg-background [background-image:var(--aura)]" aria-busy="true" />;
  if (auth === "needed") return <Login onSignedIn={() => void init()} />;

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
