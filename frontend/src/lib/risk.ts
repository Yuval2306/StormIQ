import type { Band, Level } from "./types";

export const BANDS: Band[] = ["very_low", "low", "moderate", "high", "very_high"];

export const bandIndex = (b: Band | null | undefined) => (b ? BANDS.indexOf(b) : -1);

/** CSS variable for a risk band (one-hue ordinal ramp, see globals.css). */
export const bandVar = (b: Band | null | undefined) => (b ? `var(--risk-${bandIndex(b) + 1})` : "var(--muted)");

export const bandOf = (score: number | null | undefined): Band | null => {
  if (score == null) return null;
  if (score < 20) return "very_low";
  if (score < 40) return "low";
  if (score < 60) return "moderate";
  if (score < 80) return "high";
  return "very_high";
};

/** Fixed categorical order for hubs in a comparison; colour follows the hub, never its rank. */
export const hubVar = (i: number) => `var(--hub-${(i % 4) + 1})`;

export const LEVELS: Level[] = ["normal", "elevated", "high", "critical"];
export const levelIndex = (l: Level | null | undefined) => (l ? LEVELS.indexOf(l) : 0);
export const levelVar = (l: Level) => ["var(--faint)", "var(--warn)", "var(--risk-4)", "var(--destructive)"][levelIndex(l)];

/** One decimal, as the scoring engine reports it. Formatting only; never re-computed. */
export const fmt = (v: number | null | undefined, nd = 1) => (v == null ? "–" : v.toFixed(nd));

/** Resolve a CSS variable to a concrete colour (MapLibre needs literal colours). */
export function cssVar(name: string, el: Element = document.documentElement): string {
  return getComputedStyle(el).getPropertyValue(name).trim();
}
