"use client";

import { create } from "zustand";
import { api, streamChat, Unauthorized, type ChatEvent } from "./api";
import type {
  ChatTurn,
  Hazard,
  HazardOrAll,
  Lang,
  Lens,
  Notification,
  Operational,
  Preset,
  Strategic,
  UiAction,
  Units,
} from "./types";

type Theme = "dark" | "light";

interface State {
  // preferences
  theme: Theme;
  lang: Lang;
  units: Units;
  // dashboard
  lens: Lens;
  hazard: HazardOrAll;
  preset: Preset;
  customWeights: Record<Hazard, number> | null;
  strategic: Strategic | null;
  operational: Operational | null;
  notifications: Notification[];
  unread: number;
  highlighted: string[];
  openHub: string | null;
  compare: string[];
  layers: { radar: boolean; alerts: boolean; labels: boolean };
  focusTick: number; // bumps when the map should fly to `highlighted`
  radarFrame: number; // index into RADAR_FRAMES (last = latest)
  radarPlaying: boolean;
  hovered: string | null;
  tracks: { hubId: string; geojson: GeoJSON.FeatureCollection } | null;
  // session
  auth: "unknown" | "needed" | "ok";
  loadError: boolean;
  // chat
  conversationId: string | null;
  turns: ChatTurn[];
  busy: boolean;
  controller: AbortController | null;
}

interface Actions {
  init(): Promise<void>;
  setTheme(t: Theme): void;
  setLang(l: Lang): void;
  setUnits(u: Units): void;
  setLens(l: Lens): void;
  setHazard(h: HazardOrAll): void;
  setPreset(p: Preset): void;
  setCustomWeights(w: Record<Hazard, number> | null): void;
  toggleLayer(k: keyof State["layers"]): void;
  setRadar(p: { frame?: number; playing?: boolean }): void;
  setHovered(id: string | null): void;
  showTracks(hubId: string | null): Promise<void>;
  focus(ids: string[]): void;
  setOpenHub(id: string | null): void;
  setCompare(ids: string[]): void;
  loadStrategic(): Promise<void>;
  loadOperational(): Promise<void>;
  markAllRead(): Promise<void>;
  ask(question: string): Promise<void>;
  stop(): void;
  newChat(): void;
  applyUi(a: UiAction): void;
}

const save = (k: string, v: string) => {
  try {
    localStorage.setItem(`stormiq.${k}`, v);
  } catch {}
};
const load = (k: string) => {
  try {
    return localStorage.getItem(`stormiq.${k}`);
  } catch {
    return null;
  }
};

let turnSeq = 0;

type Rec = Record<string, unknown>;
export function hubsOfCard(tool: string, data: Rec, input: Rec): string[] {
  const ids = (xs: unknown) => (Array.isArray(xs) ? xs.map((x) => (x as Rec).hub_id as string).filter(Boolean) : []);
  switch (tool) {
    case "rank_hubs":
      return ids(data.hubs).slice(0, 5);
    case "compare_hubs":
      return ids(data.hubs);
    case "get_hub_risk":
      return [((data.hub as Rec) ?? {}).hub_id as string].filter(Boolean);
    case "get_active_alerts":
      return [...new Set(ids(data.alerts))].slice(0, 8);
    case "what_if_weights":
      return ids(data.biggest_moves).slice(0, 5);
    case "get_storm_history":
    case "get_weather_history":
    case "get_alert_history":
      return [input.hub_id as string].filter(Boolean);
    case "shared_storms":
      return Array.isArray(input.hub_ids) ? (input.hub_ids as string[]) : [];
    default:
      return [];
  }
}

export const useStore = create<State & Actions>()((set, get) => ({
  theme: "dark",
  lang: "en",
  units: "imperial",
  lens: "strategic",
  hazard: "COMPOSITE",
  preset: "default",
  customWeights: null,
  strategic: null,
  operational: null,
  notifications: [],
  unread: 0,
  highlighted: [],
  openHub: null,
  compare: [],
  layers: { radar: true, alerts: true, labels: true },
  focusTick: 0,
  radarFrame: 10,
  radarPlaying: true,
  hovered: null,
  tracks: null,
  auth: "unknown",
  loadError: false,
  conversationId: null,
  turns: [],
  busy: false,
  controller: null,

  async init() {
    const lang = (load("lang") as Lang) || "en";
    const units = (load("units") as Units) || (lang === "he" ? "metric" : "imperial");
    set({ theme: (load("theme") as Theme) || "dark", lang, units });
    try {
      const s = await api.session();
      if (!s.authenticated) return set({ auth: "needed" });
      set({ auth: "ok" });
      await Promise.all([get().loadStrategic(), get().loadOperational()]);
    } catch (e) {
      if (e instanceof Unauthorized) set({ auth: "needed" });
      else set({ loadError: true, auth: "ok" });
    }
  },

  setTheme(theme) {
    document.documentElement.classList.toggle("dark", theme === "dark");
    save("theme", theme);
    set({ theme });
  },
  setLang(lang) {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "he" ? "rtl" : "ltr";
    save("lang", lang);
    // Units follow the language unless the user has chosen explicitly.
    const units = load("units.explicit") ? get().units : lang === "he" ? "metric" : "imperial";
    set({ lang, units });
  },
  setUnits(units) {
    save("units", units);
    save("units.explicit", "1");
    set({ units });
  },
  setLens(lens) {
    set({ lens });
  },
  setHazard(hazard) {
    set({ hazard });
  },
  setPreset(preset) {
    set({ preset, customWeights: null });
    void get().loadStrategic();
  },
  setCustomWeights(customWeights) {
    set({ customWeights });
    void get().loadStrategic();
  },
  toggleLayer(k) {
    set({ layers: { ...get().layers, [k]: !get().layers[k] } });
  },
  setRadar({ frame, playing }) {
    set({
      ...(frame !== undefined ? { radarFrame: frame } : {}),
      ...(playing !== undefined ? { radarPlaying: playing } : {}),
    });
  },
  setHovered(hovered) {
    set({ hovered });
  },
  async showTracks(hubId) {
    if (!hubId) return set({ tracks: null });
    try {
      const r = (await api.storms(hubId)) as unknown as { tracks: GeoJSON.FeatureCollection };
      set({ tracks: { hubId, geojson: r.tracks }, lens: "strategic", hazard: "HUR" });
      get().focus([hubId]);
    } catch {
      /* the card still shows the record */
    }
  },
  focus(ids) {
    set({ highlighted: ids, focusTick: get().focusTick + 1 });
  },
  setOpenHub(openHub) {
    set({ openHub });
    if (openHub) get().focus([openHub]);
  },
  setCompare(compare) {
    set({ compare });
  },

  async loadStrategic() {
    const { preset, customWeights } = get();
    try {
      const strategic = await api.strategic(preset, customWeights ?? undefined);
      set({ strategic, loadError: false });
    } catch (e) {
      if (e instanceof Unauthorized) set({ auth: "needed" });
      else set({ loadError: true });
    }
  },
  async loadOperational() {
    try {
      const [operational, n] = await Promise.all([api.operational(), api.notifications()]);
      set({ operational, notifications: n.notifications, unread: n.unread });
    } catch {
      /* operational data is optional for the first paint */
    }
  },
  async markAllRead() {
    const ids = get().notifications.filter((n) => !n.read).map((n) => n.id);
    if (!ids.length) return;
    await api.markRead(ids);
    set({ notifications: get().notifications.map((n) => ({ ...n, read: true })), unread: 0 });
  },

  async ask(question) {
    const q = question.trim();
    if (!q || get().busy) return;
    const id = `t${++turnSeq}`;
    const controller = new AbortController();
    const turn: ChatTurn = { id, question: q, answer: "", steps: [], cards: [], status: "streaming" };
    set({ turns: [...get().turns, turn], busy: true, controller });
    const patch = (fn: (t: ChatTurn) => ChatTurn) =>
      set({ turns: get().turns.map((t) => (t.id === id ? fn(t) : t)) });

    const onEvent = (e: ChatEvent) => {
      switch (e.type) {
        case "conversation":
          set({ conversationId: e.id });
          break;
        case "tool_status":
          patch((t) => ({
            ...t,
            steps: [...t.steps.map((s) => ({ ...s, done: true })), { tool: e.tool, label: e.label, done: false }],
          }));
          break;
        case "card": {
          patch((t) =>
            t.cards.some((c) => c.id === e.id)
              ? t
              : { ...t, cards: [...t.cards, { id: e.id, tool: e.tool, input: e.input, data: e.data }] },
          );
          // The map follows the evidence: every data card points the map at the hubs it is about.
          const ids = hubsOfCard(e.tool, e.data, e.input);
          if (ids.length) get().focus(ids);
          if (e.tool === "get_active_alerts") set({ lens: "operational" });
          // re-weighting changes the Overall score, so the map should show Overall on the long-term lens
          if (e.tool === "what_if_weights") set({ lens: "strategic", hazard: "COMPOSITE" });
          break;
        }
        case "ui_action":
          get().applyUi(e);
          break;
        case "text":
          patch((t) => ({ ...t, answer: t.answer + e.delta, steps: t.steps.map((s) => ({ ...s, done: true })) }));
          break;
        case "revise":
          patch((t) => ({ ...t, answer: "" }));
          break;
        case "sources":
          patch((t) => ({ ...t, sources: e.sources, evidence: e.evidence }));
          break;
        case "done":
          patch((t) => ({
            ...t,
            status: "done",
            grounded: e.grounded,
            ungrounded: e.ungrounded,
            revised: e.revised,
            steps: t.steps.map((s) => ({ ...s, done: true })),
          }));
          break;
        case "error":
          patch((t) => ({ ...t, status: "error", error: { code: e.code, message: e.message } }));
          break;
      }
    };

    const { conversationId, lang, units, lens, highlighted, preset, customWeights } = get();
    try {
      await streamChat(
        {
          message: q,
          conversation_id: conversationId,
          ui_language: lang,
          units,
          lens,
          selected_hubs: highlighted,
          // the agent ranks and scores with the weights the user is looking at
          weights_preset: preset,
          custom_weights: customWeights,
        },
        onEvent,
        controller.signal,
      );
    } catch (err) {
      if (err instanceof Unauthorized) set({ auth: "needed" });
      else if ((err as Error).name !== "AbortError")
        onEvent({ type: "error", code: "network", message: "The connection dropped. Please retry." });
    } finally {
      patch((t) => (t.status === "streaming" ? { ...t, status: "done" } : t));
      set({ busy: false, controller: null });
    }
  },
  stop() {
    get().controller?.abort();
  },
  newChat() {
    get().controller?.abort();
    set({ conversationId: null, turns: [], highlighted: [], compare: [], openHub: null });
  },

  applyUi(a) {
    if (a.lens !== "unchanged") set({ lens: a.lens });
    if (a.hazard !== "unchanged") set({ hazard: a.hazard });
    switch (a.action) {
      case "highlight":
        if (a.hub_ids.length) get().focus(a.hub_ids);
        break;
      case "open_hub":
        get().setOpenHub(a.hub_ids[0] ?? null);
        break;
      case "open_compare":
        set({ compare: a.hub_ids });
        get().focus(a.hub_ids);
        break;
      case "reset":
        set({ highlighted: [], compare: [], openHub: null, hazard: "COMPOSITE" });
        break;
    }
  },
}));
