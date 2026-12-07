"use client";

import { useState } from "react";
import { LockIcon } from "lucide-react";
import { useStore } from "@/lib/store";
import { api } from "@/lib/api";
import { dict } from "@/lib/i18n";
import { Button } from "@/components/ui/button";
import { Logo } from "./logo";

/** The password screen. `onSignedIn` runs after the session cookie is set. */
export function Login({ onSignedIn }: { onSignedIn: () => void }) {
  const lang = useStore((s) => s.lang);
  const t = dict[lang];
  const [pw, setPw] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  return (
    <main className="grid h-full place-items-center bg-background [background-image:var(--aura)] px-6">
      <form
        className="flex w-full max-w-sm flex-col items-center gap-6 rounded-[28px] border bg-card/80 px-7 pb-8 pt-9 shadow-[var(--shadow-card)] backdrop-blur-sm"
        onSubmit={async (e) => {
          e.preventDefault();
          setPending(true);
          try {
            if (await api.login(pw)) onSignedIn();
            else setErr(t.wrongPassword);
          } catch {
            setErr(t.tooMany);
          } finally {
            setPending(false);
          }
        }}
      >
        <div className="flex flex-col items-center text-center">
          <h1>
            <Logo className="h-12" priority />
          </h1>
          <p className="mt-3 text-sm text-muted-foreground">{t.appTagline}</p>
        </div>
        <label className="w-full">
          <span className="sr-only">{t.password}</span>
          <input
            type="password"
            autoFocus
            autoComplete="current-password"
            value={pw}
            onChange={(e) => {
              setPw(e.target.value);
              setErr(null);
            }}
            placeholder={t.password}
            aria-invalid={err ? true : undefined}
            aria-describedby={err ? "login-error" : undefined}
            className="h-12 w-full rounded-2xl border bg-background/60 px-4 text-[16px] outline-none transition-colors focus:border-[var(--iris)] focus-visible:ring-2 focus-visible:ring-[color-mix(in_oklab,var(--iris)_35%,transparent)]"
          />
        </label>
        {err && (
          <p id="login-error" role="alert" className="-mt-3 text-sm text-destructive">
            {err}
          </p>
        )}
        <Button type="submit" size="lg" disabled={pending} className="h-12 w-full rounded-2xl text-[15px]">
          <LockIcon data-icon="inline-start" />
          {t.signIn}
        </Button>
      </form>
    </main>
  );
}
