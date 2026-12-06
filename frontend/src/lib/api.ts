import type { Card, Evidence, Hazard, Lang, Lens, Notification, Operational, Preset, Source, Strategic, UiAction, Units } from "./types";

export class Unauthorized extends Error {}

async function getJSON<T>(path: string): Promise<T> {
  const r = await fetch(path, { credentials: "same-origin", cache: "no-store" });
  if (r.status === 401) throw new Unauthorized();
  if (!r.ok) throw new Error(`${path} → ${r.status}`);
  return r.json() as Promise<T>;
}

export const api = {
  session: () => getJSON<{ authenticated: boolean; gate_enabled?: boolean }>("/api/auth/session"),
  login: async (password: string) => {
    const r = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ password }),
    });
    if (r.status === 429) throw new Error("too_many");
    return r.ok;
  },
  strategic: (preset: string, weights?: Record<string, number>) => {
    const q = weights
      ? `weights=${Object.entries(weights).map(([k, v]) => `${k}:${v}`).join(",")}`
      : `preset=${preset}`;
    return getJSON<Strategic>(`/api/strategic?${q}`);
  },
  hub: (id: string) => getJSON<Strategic>(`/api/strategic/${id}`),
  operational: () => getJSON<Operational>("/api/operational"),
  notifications: () => getJSON<{ notifications: Notification[]; unread: number }>("/api/notifications"),
  markRead: (ids: number[]) =>
    fetch("/api/notifications/read", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(ids),
    }),
  storms: (id: string) => getJSON<StormHistory>(`/api/storms/${id}`),
};

export interface StormHistory {
  hub_id: string;
  [k: string]: unknown;
}

// ---- streaming chat (Server-Sent Events over a POST body)
export type ChatEvent =
  | { type: "conversation"; id: string }
  | { type: "tool_status"; tool: string; label: string }
  | ({ type: "ui_action" } & UiAction)
  | ({ type: "card" } & Card)
  | { type: "text"; delta: string }
  | { type: "revise" }
  | { type: "sources"; sources: Source[]; evidence: Evidence[] }
  | { type: "done"; conversation_id: string; grounded: boolean; ungrounded: string[]; revised: boolean; tools: string[] }
  | { type: "error"; code: string; message: string };

export interface ChatRequest {
  message: string;
  conversation_id: string | null;
  ui_language: Lang;
  units: Units;
  lens: Lens;
  selected_hubs: string[];
  weights_preset: Preset;
  custom_weights: Record<Hazard, number> | null;
}

export async function streamChat(body: ChatRequest, onEvent: (e: ChatEvent) => void, signal?: AbortSignal) {
  const r = await fetch("/api/chat", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  if (r.status === 401) throw new Unauthorized();
  if (!r.ok || !r.body) {
    onEvent({ type: "error", code: "http", message: `The assistant is unavailable (HTTP ${r.status}).` });
    return;
  }
  const reader = r.body.pipeThrough(new TextDecoderStream()).getReader();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += value;
    let i: number;
    while ((i = buf.indexOf("\n\n")) >= 0) {
      const chunk = buf.slice(0, i);
      buf = buf.slice(i + 2);
      const data = chunk
        .split("\n")
        .filter((l) => l.startsWith("data:"))
        .map((l) => l.slice(5).trimStart())
        .join("\n");
      if (data) onEvent(JSON.parse(data) as ChatEvent);
    }
  }
}
