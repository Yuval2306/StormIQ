export type Hazard = "HUR" | "FLD" | "WIN" | "HEAT" | "COLD";
export type HazardOrAll = Hazard | "COMPOSITE";
export type Band = "very_low" | "low" | "moderate" | "high" | "very_high";
export type Lens = "strategic" | "operational";
export type Level = "normal" | "elevated" | "high" | "critical";
export type Lang = "en" | "he";
export type Units = "imperial" | "metric";
export type Preset = "default" | "equal" | "asset_protection" | "continuity";

export const HAZARDS: Hazard[] = ["HUR", "FLD", "WIN", "HEAT", "COLD"];

export interface Hub {
  id: string;
  name_en: string;
  name_he: string;
  state: string;
  region: string;
  lat: number;
  lon: number;
  is_port: boolean;
  county: string;
}

export interface Contribution {
  key: string;
  label_en: string;
  label_he: string;
  kind: string;
  unit: string;
  raw: number | null;
  status: string;
  sub_score: number | null;
  weight: number;
  effective_weight: number;
  source: string;
}

export interface HazardScore {
  hazard: Hazard;
  score: number | null;
  band: Band | null;
  confidence: "high" | "medium" | "low";
  range: [number, number] | null;
  coverage: number;
  caveats: string[];
  contributions?: Contribution[] | null;
}

export interface HubStrategic {
  hub: Hub;
  rank: number | null;
  rank_p5_p95: [number, number] | null;
  tied_with: string[];
  composite: number | null;
  composite_range: [number, number] | null;
  composite_band: Band | null;
  composite_complete: boolean;
  peak_hazard: Hazard | null;
  peak_score: number | null;
  peak_masked: boolean;
  hazards: Record<Hazard, HazardScore>;
}

export interface Strategic {
  schema_version: string;
  methodology_version: string;
  data_as_of: string;
  weights: Record<Hazard, number>;
  hubs: HubStrategic[];
}

export interface OpAlert {
  id: string;
  event: string;
  hazard: Hazard | null;
  points: number;
  matched_on: "zone" | "county";
  severity: string | null;
  headline: string | null;
  onset: string | null;
  ends: string | null;
}

export interface Operational {
  updated_at: string | null;
  /** No successful NWS poll for over 30 minutes: levels shown are the last known ones. */
  stale?: boolean;
  age_minutes?: number | null;
  hubs: Record<string, { level: Level; score: number; updated_at: string; alert_ids: string[]; alerts: OpAlert[] }>;
}

export interface Notification {
  id: number;
  created_at: string;
  hub_id: string;
  kind: string;
  from_level: string | null;
  to_level: string | null;
  direction: string | null;
  detail: Record<string, unknown> | null;
  read: boolean;
}

// ---- chat
export interface Card {
  id: string;
  tool: string;
  input: Record<string, unknown>;
  data: Record<string, unknown>;
}

export interface SourceRecord {
  label: string;
  url: string;
}

/** A dataset behind an answer, with the exact records (stations, counties, archive entries) it drew on. */
export interface Source {
  name: string;
  period: string;
  url: string;
  records?: SourceRecord[];
}

/** One successful data-tool call of a turn: what was asked and the exact values returned. */
export interface Evidence {
  id: string;
  tool: string;
  input: Record<string, unknown>;
  data: Record<string, unknown>;
}

export interface ToolStep {
  tool: string;
  label: string;
  done: boolean;
}

export interface ChatTurn {
  id: string;
  question: string;
  answer: string;
  steps: ToolStep[];
  cards: Card[];
  status: "streaming" | "done" | "error";
  grounded?: boolean;
  ungrounded?: string[];
  sources?: Source[];
  evidence?: Evidence[];
  revised?: boolean;
  error?: { code: string; message: string };
}

export type UiAction = {
  action: "highlight" | "open_hub" | "open_compare" | "set_lens" | "set_hazard" | "reset";
  hub_ids: string[];
  lens: Lens | "unchanged";
  hazard: HazardOrAll | "unchanged";
};
