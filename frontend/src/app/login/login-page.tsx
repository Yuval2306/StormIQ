"use client";

import { useEffect, useSyncExternalStore } from "react";
import { useStore } from "@/lib/store";
import { Login } from "@/components/shell/login";

const noop = () => () => {};

/** Signed-out visitors land here (src/proxy.ts). A full navigation after signing in lets the proxy see the new cookie. */
export function LoginPage() {
  const auth = useStore((s) => s.auth);
  const loadError = useStore((s) => s.loadError);
  // false in the static HTML, true once running in the browser (where the saved language is known)
  const mounted = useSyncExternalStore(noop, () => true, () => false);

  useEffect(() => {
    void useStore.getState().init(); // loads the saved language and theme, then checks the session
  }, []);

  // Already signed in (or no password configured): go to the dashboard.
  useEffect(() => {
    if (auth === "ok" && !loadError) window.location.replace("/");
  }, [auth, loadError]);

  if (!mounted) return <div className="h-full bg-background [background-image:var(--aura)]" />;
  return <Login onSignedIn={() => window.location.replace("/")} />;
}
